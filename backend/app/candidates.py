from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, case, func, literal_column, select
from sqlalchemy.orm import Session

from app.accounts import Account
from app.boolean_search import QuerySyntaxError, compile_sql, parse
from app.llm import build_provider
from app.natural_search import interpret_search
from app.recruitment import Candidate, SavedSearch, SourceFile
from app.semantic import reciprocal_rank_fusion, semantic_ids


class CandidateEdit(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=100)
    industry: str | None = Field(default=None, max_length=120)
    profession: str | None = Field(default=None, max_length=120)
    specialty: str | None = Field(default=None, max_length=120)
    years_experience: int | None = Field(default=None, ge=0, le=99)


class NaturalSearchInput(BaseModel):
    text: str = Field(min_length=1, max_length=1024)


class SavedSearchInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    query: str = Field(default="", max_length=1024)
    filters: dict[str, str] = Field(default_factory=dict)


def candidate_summary(candidate: Candidate) -> dict[str, Any]:
    fields = CandidateEdit.model_fields.keys()
    return {"id": candidate.id, **{key: getattr(candidate, key) for key in fields}}


def refresh_search_text(db: Session, candidate: Candidate) -> None:
    raw = db.scalars(
        select(SourceFile.extracted_text).where(
            SourceFile.candidate_id == candidate.id, SourceFile.deleted_at.is_(None),
            SourceFile.extracted_text.is_not(None),
        )
    )
    profile = candidate_summary(candidate)
    heading = "\n".join(str(profile[key]) for key in (
        "name", "city", "state", "industry", "profession", "specialty"
    ) if profile[key] is not None)
    candidate.search_text = "\n".join([heading, *(text for text in raw if text)])[:150000]


def create_candidate_router(
    database: Callable[[], Iterator[Session]],
    current_account: Callable[..., Account],
    require_origin: Callable[..., None],
) -> APIRouter:
    router = APIRouter(prefix="/api")
    db_dep = Depends(database)
    account_dep = Depends(current_account)
    write_guard = [Depends(require_origin)]

    @router.get("/candidates")
    def candidates(
        db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
        q: Annotated[str, Query(max_length=1024)] = "",
        industry: str | None = None,
        profession: str | None = None,
        specialty: str | None = None,
        city: str | None = None,
        state: str | None = None,
        min_experience: Annotated[int | None, Query(ge=0, le=99)] = None,
        skill: str | None = None,
        license: str | None = None,
        certification: str | None = None,
        page: Annotated[int, Query(ge=1, le=10000)] = 1,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        sort: str = "newest",
        mode: Literal["keyword", "hybrid"] = "keyword",
    ) -> dict[str, Any]:
        stmt = select(Candidate)
        text = Candidate.search_text.__clause_element__()
        postgres = db.get_bind().dialect.name == "postgresql"
        vector = func.to_tsvector(literal_column("'simple'::regconfig"), text)
        for column, expected in ((Candidate.industry, industry), (Candidate.profession, profession),
                                 (Candidate.specialty, specialty),
                                 (Candidate.city, city), (Candidate.state, state)):
            if expected:
                choices = [part.strip().lower() for part in expected.split(",")]
                condition: ColumnElement[bool] = func.lower(column).in_(choices)
                missing = {"industry": "unverified", "profession": "needs review"}.get(column.key)
                if missing in choices:
                    condition = condition | (func.coalesce(column, "") == "")
                stmt = stmt.where(condition)
        if min_experience is not None:
            stmt = stmt.where(Candidate.years_experience >= min_experience)
        for field, expected in (("skills", skill), ("licenses", license),
                                ("certifications", certification)):
            if expected:
                quoted = '"' + expected.strip().replace('"', '\\"') + '"'
                stmt = stmt.where(func.lower(Candidate.profile[field].as_string()).contains(
                    quoted.lower(), autoescape=True
                ))
        orders: dict[str, ColumnElement[Any]] = {"newest": Candidate.created_at.desc(), "name": Candidate.name.asc(),
                 "experience": Candidate.years_experience.desc().nullslast()}
        order = orders.get(sort)
        if order is None:
            raise HTTPException(422, "Choose newest, name or experience sorting")
        filtered = stmt
        if q.strip():
            try:
                stmt = stmt.where(compile_sql(parse(q), vector, text, postgres=postgres))
            except QuerySyntaxError as exc:
                raise HTTPException(422, str(exc)) from exc
        if q.strip() and mode == "hybrid" and postgres:
            allowed_ids = filtered.with_only_columns(Candidate.id)
            with httpx.Client(timeout=10, trust_env=False) as client:
                semantic = semantic_ids(db, build_provider(client), q, allowed_ids)
            if semantic:
                lexical = list(db.scalars(
                    stmt.with_only_columns(Candidate.id).order_by(order, Candidate.id).limit(200)
                ))
                merged = reciprocal_rank_fusion(lexical, semantic)
                positions = {identity: index for index, identity in enumerate(merged)}
                rows = db.scalars(filtered.where(Candidate.id.in_(merged))
                                  .order_by(case(positions, value=Candidate.id))
                                  .offset((page - 1) * limit).limit(limit))
                return {"items": [candidate_summary(candidate) for candidate in rows],
                        "total": len(merged), "page": page}
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = db.scalars(stmt.order_by(order, Candidate.id).offset((page - 1) * limit).limit(limit))
        return {"items": [candidate_summary(candidate) for candidate in rows],
                "total": total, "page": page}

    def get_candidate(db: Session, candidate_id: UUID) -> Candidate:
        candidate = db.get(Candidate, candidate_id)
        if candidate is None:
            raise HTTPException(404, "Candidate not found")
        return candidate

    @router.get("/candidates/{candidate_id}")
    def detail(
        candidate_id: UUID, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
        include_resume_text: bool = False,
    ) -> dict[str, Any]:
        candidate = get_candidate(db, candidate_id)
        sources = db.scalars(select(SourceFile).where(
            SourceFile.candidate_id == candidate_id, SourceFile.deleted_at.is_(None),
            SourceFile.suppressed.is_(False)
        ).order_by(SourceFile.id))
        return {**candidate_summary(candidate), "profile": candidate.profile,
                "industry_origin": ("Recruiter correction" if "industry" in candidate.corrections
                                    else candidate.profile.get("industry_origin")),
                "sources": [{"id": source.id, "web_url": source.original_url,
                             **({"text": source.extracted_text} if include_resume_text else {})} for source in sources]}

    @router.patch("/candidates/{candidate_id}", dependencies=write_guard)
    def edit(
        candidate_id: UUID, data: CandidateEdit, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        candidate = get_candidate(db, candidate_id)
        changes = data.model_dump(exclude_unset=True)
        for key, value in changes.items():
            setattr(candidate, key, value)
        candidate.corrections = {**candidate.corrections, **changes}
        refresh_search_text(db, candidate)
        db.commit()
        return candidate_summary(candidate)

    @router.post("/searches/interpret", dependencies=write_guard)
    def interpret(
        data: NaturalSearchInput, account: Annotated[Account, account_dep],
    ) -> dict[str, str | dict[str, str]]:
        return interpret_search(data.text)

    @router.get("/searches")
    def saved(
        db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> list[dict[str, Any]]:
        return [{"id": row.id, "name": row.name, **row.criteria} for row in db.scalars(
            select(SavedSearch).where(SavedSearch.owner_id == account.id).order_by(SavedSearch.name)
        )]

    @router.post("/searches", status_code=201, dependencies=write_guard)
    def save(
        data: SavedSearchInput, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        if data.query.strip():
            try:
                parse(data.query)
            except QuerySyntaxError as exc:
                raise HTTPException(422, str(exc)) from exc
        row = db.scalar(select(SavedSearch).where(
            SavedSearch.owner_id == account.id, SavedSearch.name == data.name
        ))
        criteria = data.model_dump(exclude={"name"})
        if row is None:
            row = SavedSearch(owner_id=account.id, name=data.name, criteria=criteria)
            db.add(row)
        else:
            row.criteria = criteria
        db.commit()
        return {"id": row.id, "name": row.name, **row.criteria}

    return router
