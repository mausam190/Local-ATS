import csv
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from io import BytesIO, StringIO
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Response
from openpyxl import Workbook  # type: ignore[import-untyped]
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.accounts import Account
from app.recruitment import Activity, Application, Candidate, Stage, Vacancy


def report_data(db: Session) -> dict[str, Any]:
    job_rows = db.execute(
        select(Vacancy.id, Vacancy.title, Vacancy.status, func.count(Application.id))
        .outerjoin(Application, Application.vacancy_id == Vacancy.id)
        .group_by(Vacancy.id, Vacancy.title, Vacancy.status).order_by(Vacancy.title)
    )
    jobs = [{"job_id": job_id, "title": title, "status": status, "applications": count}
            for job_id, title, status, count in job_rows]
    current_stage = dict(db.execute(
        select(Stage.name, func.count(Application.id))
        .join(Application, Application.stage_id == Stage.id).group_by(Stage.name)
    ).tuples().all())
    milestones: dict[str, set[Any]] = {}
    time_to_fill: dict[Any, int] = {}
    recruiter_events: Counter[str] = Counter()
    activity = db.execute(
        select(Activity, Account.email, Vacancy.id, Vacancy.created_at)
        .outerjoin(Account, Account.id == Activity.actor_id)
        .outerjoin(Application, Application.id == Activity.application_id)
        .outerjoin(Vacancy, Vacancy.id == Application.vacancy_id)
        .order_by(Activity.created_at)
    )
    for event, email, vacancy_id, created in activity:
        if email:
            recruiter_events[email] += 1
        stage = event.details.get("stage")
        if event.kind == "stage_changed" and isinstance(stage, str):
            milestones.setdefault(stage, set()).add(event.application_id)
        if stage == "Placed" and vacancy_id and created and vacancy_id not in time_to_fill:
            event_date = event.created_at.replace(tzinfo=event.created_at.tzinfo or UTC)
            vacancy_date = created.replace(tzinfo=created.tzinfo or UTC)
            time_to_fill[vacancy_id] = max(0, (event_date - vacancy_date).days)
    submissions = milestones.get("Submitted", set())
    interviewed = milestones.get("Interview scheduled", set())
    offered = milestones.get("Offer extended", set())
    submitted = len(submissions)
    interviews = len(milestones.get("Interview scheduled", set()))
    offers = len(milestones.get("Offer extended", set()))
    placed = len(milestones.get("Placed", set()))
    return {
        "candidates": db.scalar(select(func.count()).select_from(Candidate)),
        "jobs": [{**job, "time_to_fill_days": time_to_fill.get(job["job_id"])} for job in jobs],
        "current_stage": current_stage,
        "milestones": {"submitted": submitted, "interviews": interviews,
                       "offers": offers, "placements": placed},
        "conversion": {"submission_to_interview": len(submissions & interviewed) / submitted if submitted else None,
                       "interview_to_offer": len(interviewed & offered) / interviews if interviews else None},
        "recruiter_activity": dict(recruiter_events),
        "generated_at": datetime.now(UTC).isoformat(),
    }


def export_row(values: list[Any]) -> list[Any]:
    return ["'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@",
                                                                     "\t", "\r", "\n"))
            else value for value in values]


def create_reports_router(
    database: Callable[[], Iterator[Session]], current_account: Callable[..., Account],
) -> APIRouter:
    router = APIRouter(prefix="/api/reports")
    db_dep = Depends(database)
    account_dep = Depends(current_account)

    @router.get("")
    def report(
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        return report_data(db)

    @router.get("/export")
    def export(
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
        format: Literal["csv", "xlsx"] = "csv",
    ) -> Response:
        data = report_data(db)
        columns = ["title", "status", "applications", "time_to_fill_days"]
        rows = [export_row([job[column] for column in columns]) for job in data["jobs"]]
        headers = {"Content-Disposition": f'attachment; filename="recruitment-jobs.{format}"'}
        if format == "csv":
            output = StringIO()
            writer = csv.writer(output)
            writer.writerow(columns)
            writer.writerows(rows)
            return Response(output.getvalue(), media_type="text/csv", headers=headers)
        workbook = Workbook()
        sheet = workbook.active
        if sheet is None:
            raise RuntimeError("Report worksheet is unavailable")
        sheet.title = "Job progress"
        sheet.append(columns)
        for row in rows:
            sheet.append(row)
        attachment = BytesIO()
        workbook.save(attachment)
        return Response(attachment.getvalue(), headers=headers,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    return router
