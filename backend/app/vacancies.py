from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.accounts import Account, Role
from app.candidates import candidate_summary
from app.job_requirements import extract_requirements
from app.recruitment import Activity, Application, Candidate, SourceFile, Stage, Vacancy
from app.screening import assessments_for, screening_for

STAGES = (
    "Sourced", "Contacted", "Interested", "Screening", "Qualified", "Submitted",
    "Interview scheduled", "Offer extended", "Offer accepted", "Placed",
    "On hold", "Not interested", "Rejected",
)


class RequirementInput(BaseModel):
    text: str = Field(min_length=1, max_length=200)
    mandatory: bool = True


class VacancyInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    status: str = Field(default="active", pattern="^(active|closed|on_hold|archived)$")
    location: str | None = Field(default=None, max_length=200)
    pay_rate: str | None = Field(default=None, max_length=120)
    shift: str | None = Field(default=None, max_length=120)
    contract_duration: str | None = Field(default=None, max_length=120)
    deadline: date | None = None
    client: str | None = Field(default=None, max_length=200)
    facility: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=25000)
    requirements: list[RequirementInput] = Field(default_factory=list, max_length=50)


class ApplicationInput(BaseModel):
    candidate_id: UUID


class InterviewInput(BaseModel):
    interview_at: datetime | None = None


class MoveInput(BaseModel):
    stage_id: UUID


class OverrideInput(BaseModel):
    assessment: str = Field(pattern="^(recommended|hold|not_recommended)$")
    reason: str = Field(min_length=1, max_length=2000)


class StageInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def vacancy_view(vacancy: Vacancy, account: Account) -> dict[str, Any]:
    confidential = {"client", "facility"} if account.role != Role.ADMIN else set()
    fields = VacancyInput.model_fields.keys() - confidential
    return {"id": vacancy.id, **{key: getattr(vacancy, key) for key in fields}}


def create_vacancy_router(
    database: Callable[[], Iterator[Session]],
    current_account: Callable[..., Account],
    require_origin: Callable[..., None],
) -> APIRouter:
    router = APIRouter(prefix="/api")
    db_dep = Depends(database)
    account_dep = Depends(current_account)
    write_guard = [Depends(require_origin)]

    def get_vacancy(db: Session, identity: UUID) -> Vacancy:
        vacancy = db.get(Vacancy, identity)
        if vacancy is None:
            raise HTTPException(404, "Job opening not found")
        return vacancy

    def update_vacancy(db: Session, vacancy: Vacancy, data: VacancyInput, account: Account) -> None:
        for key, value in data.model_dump().items():
            if key not in {"client", "facility"} or account.role == Role.ADMIN:
                setattr(vacancy, key, value)
        if not vacancy.requirements and vacancy.description:
            vacancy.requirements = extract_requirements(db, vacancy.description)

    @router.get("/dashboard")
    def dashboard(
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        candidate_count = db.scalar(select(func.count()).select_from(Candidate))
        active_jobs = db.scalar(select(func.count()).select_from(Vacancy).where(
            Vacancy.status == "active"
        ))
        stage_counts = db.execute(
            select(Stage.name, func.count(Application.id))
            .join(Application, Application.stage_id == Stage.id).group_by(Stage.name)
        )
        recent = db.scalars(select(Candidate).order_by(Candidate.created_at.desc()).limit(5))
        interviews = db.execute(
            select(Application.interview_at, Candidate.id, Candidate.name, Vacancy.title)
            .join(Candidate, Candidate.id == Application.candidate_id)
            .join(Vacancy, Vacancy.id == Application.vacancy_id)
            .where(Application.interview_at >= datetime.now(UTC))
            .order_by(Application.interview_at).limit(8)
        )
        return {"upcoming_interviews": [
                    {"at": at, "candidate_id": cid, "name": name, "job": title}
                    for at, cid, name, title in interviews
                ], "total_candidates": candidate_count, "active_jobs": active_jobs,
                "stages": dict(stage_counts.tuples().all()),
                "recent": [candidate_summary(candidate) for candidate in recent]}

    @router.get("/jobs")
    def jobs(
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> list[dict[str, Any]]:
        return [vacancy_view(vacancy, account) for vacancy in db.scalars(
            select(Vacancy).order_by(Vacancy.created_at.desc()).limit(500)
        )]

    @router.post("/jobs", status_code=201, dependencies=write_guard)
    def create_job(
        data: VacancyInput, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        vacancy = Vacancy()
        update_vacancy(db, vacancy, data, account)
        db.add(vacancy)
        db.flush()
        db.add_all(Stage(vacancy_id=vacancy.id, name=name, position=index, category=name.lower())
                   for index, name in enumerate(STAGES))
        db.commit()
        return vacancy_view(vacancy, account)

    @router.get("/jobs/{job_id}")
    def job(
        job_id: UUID, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        return vacancy_view(get_vacancy(db, job_id), account)

    @router.put("/jobs/{job_id}", dependencies=write_guard)
    def change_job(
        job_id: UUID, data: VacancyInput, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        vacancy = get_vacancy(db, job_id)
        update_vacancy(db, vacancy, data, account)
        db.commit()
        return vacancy_view(vacancy, account)

    @router.get("/jobs/{job_id}/pipeline")
    def pipeline(
        job_id: UUID, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> list[dict[str, Any]]:
        get_vacancy(db, job_id)
        stages = db.scalars(select(Stage).where(Stage.vacancy_id == job_id).order_by(Stage.position))
        view: dict[UUID, dict[str, Any]] = {
            stage.id: {"id": stage.id, "name": stage.name, "applications": []} for stage in stages
        }
        for application, candidate in db.execute(
            select(Application, Candidate).join(Candidate, Candidate.id == Application.candidate_id)
            .where(Application.vacancy_id == job_id).order_by(Application.created_at)
        ):
            view[application.stage_id]["applications"].append(
                {"id": application.id, "candidate": candidate_summary(candidate),
                 "interview_at": application.interview_at}
            )
        return list(view.values())

    @router.post("/jobs/{job_id}/stages", status_code=201, dependencies=write_guard)
    def add_stage(
        job_id: UUID, data: StageInput, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        vacancy = db.get(Vacancy, job_id, with_for_update=True)
        if vacancy is None:
            raise HTTPException(404, "Job opening not found")
        stages = list(db.scalars(select(Stage).where(Stage.vacancy_id == job_id)))
        if any(stage.name.lower() == data.name.strip().lower() for stage in stages):
            raise HTTPException(409, "That stage already exists")
        if not data.name.strip():
            raise HTTPException(422, "Enter a stage name")
        stage = Stage(vacancy_id=job_id, name=data.name.strip(),
                      position=max((value.position for value in stages), default=-1) + 1)
        db.add(stage)
        db.commit()
        return {"id": stage.id, "name": stage.name}

    @router.post("/jobs/{job_id}/applications", status_code=201, dependencies=write_guard)
    def apply(
        job_id: UUID, data: ApplicationInput, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        vacancy = db.get(Vacancy, job_id, with_for_update=True)
        if vacancy is None or db.get(Candidate, data.candidate_id) is None:
            raise HTTPException(404, "Job or candidate not found")
        existing = db.scalar(select(Application).where(
            Application.vacancy_id == job_id, Application.candidate_id == data.candidate_id
        ))
        if existing is not None:
            return {"id": existing.id, "stage_id": existing.stage_id}
        stage = db.scalar(select(Stage).where(Stage.vacancy_id == job_id)
                          .order_by(Stage.position).limit(1))
        if stage is None:
            raise HTTPException(409, "Create a pipeline stage for this job")
        application = Application(vacancy_id=job_id, candidate_id=data.candidate_id,
                                  stage_id=stage.id)
        db.add(application)
        db.flush()
        db.add(Activity(candidate_id=data.candidate_id, application_id=application.id,
                        actor_id=account.id, kind="application_created"))
        db.commit()
        return {"id": application.id, "stage_id": application.stage_id}

    @router.patch("/jobs/{job_id}/applications/{application_id}", dependencies=write_guard)
    def move(
        job_id: UUID, application_id: UUID, data: MoveInput, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        application = db.get(Application, application_id, with_for_update=True)
        stage = db.get(Stage, data.stage_id)
        if (application is None or application.vacancy_id != job_id
                or stage is None or stage.vacancy_id != job_id):
            raise HTTPException(404, "Application or stage not found")
        if application.stage_id != stage.id:
            db.add(Activity(candidate_id=application.candidate_id, application_id=application.id,
                            actor_id=account.id, kind="stage_changed",
                            details={"from": str(application.stage_id), "to": str(stage.id),
                                     "stage": stage.name,
                                     "when": datetime.now(UTC).isoformat()}))
            application.stage_id = stage.id
            db.commit()
        return {"id": application.id, "stage_id": application.stage_id}

    @router.patch("/jobs/{job_id}/applications/{application_id}/interview",
                  dependencies=write_guard)
    def interview(
        job_id: UUID, application_id: UUID, data: InterviewInput,
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        application = db.get(Application, application_id, with_for_update=True)
        if application is None or application.vacancy_id != job_id:
            raise HTTPException(404, "Application not found")
        when = data.interview_at
        if when is not None and when.utcoffset() is None:
            raise HTTPException(422, "Specify an interview time with a time zone")
        application.interview_at = when
        db.add(Activity(candidate_id=application.candidate_id, application_id=application.id,
                        actor_id=account.id, kind="interview_updated"))
        db.commit()
        return {"id": application.id, "interview_at": application.interview_at}

    @router.get("/jobs/{job_id}/matches")
    def matches(
        job_id: UUID, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> list[dict[str, Any]]:
        vacancy = get_vacancy(db, job_id)
        if not vacancy.requirements:
            return []
        search = func.lower(Candidate.search_text)


        terms = [str(requirement["text"]).lower() for requirement in vacancy.requirements]
        conditions: list[ColumnElement[bool]]
        if db.get_bind().dialect.name == "postgresql":
            vector = func.to_tsvector(literal_column("'simple'::regconfig"), Candidate.search_text)
            conditions = [vector.bool_op("@@")(func.phraseto_tsquery(
                literal_column("'simple'::regconfig"), term
            )) for term in terms]
        else:
            conditions = [search.contains(term, autoescape=True) for term in terms]
        candidates = list(db.scalars(select(Candidate).where(or_(*conditions))
                                     .order_by(Candidate.created_at.desc()).limit(500)))
        evidence_by_candidate: dict[UUID, list[str]] = {}
        for candidate_id, raw in db.execute(select(SourceFile.candidate_id, SourceFile.extracted_text)
                                            .where(SourceFile.candidate_id.in_(
                                                [candidate.id for candidate in candidates]),
                                                SourceFile.deleted_at.is_(None))):
            if candidate_id is not None and raw:
                evidence_by_candidate.setdefault(candidate_id, []).extend(raw.splitlines())
        output: list[tuple[int, dict[str, Any]]] = []
        for candidate in candidates:
            score, assessments = assessments_for(
                vacancy.requirements, evidence_by_candidate.get(candidate.id, [])
            )
            if score:
                output.append((score, {"candidate": candidate_summary(candidate), "score": score,
                                       "requirements": assessments}))
        return [item for _, item in sorted(output, key=lambda match: match[0], reverse=True)[:50]]

    @router.get("/jobs/{job_id}/screen/{candidate_id}")
    def screen(
        job_id: UUID, candidate_id: UUID, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        vacancy = get_vacancy(db, job_id)
        candidate = db.get(Candidate, candidate_id)
        if candidate is None:
            raise HTTPException(404, "Candidate not found")
        rows = db.scalars(select(SourceFile.extracted_text).where(
            SourceFile.candidate_id == candidate_id, SourceFile.deleted_at.is_(None)
        ))
        lines = [line for raw in rows if raw for line in raw.splitlines()]
        score, assessments = assessments_for(vacancy.requirements, lines)
        return {"score": score, "requirements": assessments,
                **screening_for(candidate.profile, assessments)}

    @router.post("/jobs/{job_id}/matches/{candidate_id}/override", dependencies=write_guard)
    def override(
        job_id: UUID, candidate_id: UUID, data: OverrideInput,
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, str]:
        get_vacancy(db, job_id)
        if db.get(Candidate, candidate_id) is None:
            raise HTTPException(404, "Candidate not found")
        db.add(Activity(candidate_id=candidate_id, actor_id=account.id,
                        kind="match_overridden", details={"job_id": str(job_id),
                        "assessment": data.assessment, "reason": data.reason}))
        db.commit()
        return {"status": "recorded"}

    return router
