from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.accounts import Account, AuditEvent, LoginSession, PasswordReset, Role
from app.candidate_activity import create_candidate_activity_router
from app.candidates import create_candidate_router
from app.imports import ImportSource, approve_bulk, pilot_ready, work_kind
from app.passwords import hash_password, verify_password
from app.privacy import PrivacySettings, external_allowed
from app.queue import WorkItem
from app.rate_limit import RequestLimit
from app.recruitment import Candidate, SourceFile
from app.reporting import create_reports_router
from app.retention import candidate_for_purge, purge_candidate
from app.tokens import SessionTokens
from app.vacancies import create_vacancy_router

COOKIE = "ats_session"
SESSION_SECONDS = 1800
RESET_SECONDS = 1800


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        return normalize_email(email)


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    parts = value.split("@")
    if len(parts) != 2 or not all(parts) or any(char.isspace() for char in value):
        raise ValueError("Enter a valid email address")
    return value


class NewAccount(LoginInput):
    password: str = Field(min_length=12, max_length=256)
    role: Role = Role.RECRUITER


class InviteInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: Role = Role.RECRUITER


class AccountOutput(BaseModel):
    id: UUID
    email: str
    role: Role


class ResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class PrivacyInput(BaseModel):
    allow_external_resume_ai: bool


class ResetInput(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=256)


def account_output(account: Account) -> AccountOutput:
    return AccountOutput(id=account.id, email=account.email, role=Role(account.role))


def log_event(
    db: Session, action: str, actor_id: UUID | None = None, subject_id: UUID | None = None
) -> None:
    db.add(AuditEvent(
        actor_id=actor_id, subject_id=subject_id, action=action, occurred_at=int(time())
    ))


def create_auth_router(
    sessions: sessionmaker[Session],
    secret: str,
    origin: str,
    send_reset: Callable[[str, str], None],
    team_origins: frozenset[str] = frozenset(),
) -> APIRouter:
    router = APIRouter()
    tokens = SessionTokens(secret, timedelta(seconds=SESSION_SECONDS))
    dummy_hash = hash_password(token_urlsafe(32))
    rate = RequestLimit(30)

    def throttle(request: Request) -> None:
        host = request.client.host if request.client else "local"
        rate.check(request.url.path + ":" + host)

    def database() -> Iterator[Session]:
        with sessions() as db:
            yield db

    def require_origin(request: Request) -> None:
        provided = request.headers.get("origin")
        if team_origins:
            if provided in team_origins and provided == str(request.base_url).rstrip("/"):
                return
            raise HTTPException(403, "Request origin is not allowed")
        if provided != origin:
            raise HTTPException(403, "Request origin is not allowed")

    def active_session(
        db: Annotated[Session, Depends(database)],
        cookie: Annotated[str | None, Cookie(alias=COOKIE)] = None,
    ) -> LoginSession:
        session_id = tokens.session_id(cookie) if cookie else None
        session = db.get(LoginSession, session_id) if session_id else None
        if session is None or session.expires_at <= int(time()):
            raise HTTPException(401, "Sign in to continue")
        return session

    def current_account(
        db: Annotated[Session, Depends(database)],
        login: Annotated[LoginSession, Depends(active_session)],
    ) -> Account:
        account = db.get(Account, login.account_id)
        if account is None or not account.active or (team_origins and account.email == "admin@example.test"):
            raise HTTPException(401, "Sign in to continue")
        return account

    def admin_only(account: Annotated[Account, Depends(current_account)]) -> Account:
        if account.role != Role.ADMIN:
            raise HTTPException(403, "Administrator access required")
        return account

    @router.post("/api/auth/login", dependencies=[Depends(require_origin), Depends(throttle)])
    def login(
        data: LoginInput, response: Response, request: Request, db: Annotated[Session, Depends(database)]
    ) -> AccountOutput:
        account = db.scalar(select(Account).where(Account.email == data.email))
        valid_password = verify_password(
            data.password, account.password_hash if account else dummy_hash
        )
        if not valid_password or account is None or not account.active or (team_origins and account.email == "admin@example.test"):
            log_event(db, "login_failed", subject_id=account.id if account else None)
            db.commit()
            raise HTTPException(401, "Email or password is incorrect")
        session_id = uuid4()
        db.add(LoginSession(
            id=session_id, account_id=account.id, expires_at=int(time()) + SESSION_SECONDS
        ))
        log_event(db, "login", account.id)
        db.commit()
        response.set_cookie(
            COOKIE, tokens.issue(session_id), max_age=SESSION_SECONDS,
            httponly=True, secure=request.url.scheme == "https" if team_origins else origin.startswith("https://"), samesite="strict",
        )
        return account_output(account)

    @router.get("/api/auth/me")
    def me(account: Annotated[Account, Depends(current_account)]) -> AccountOutput:
        return account_output(account)

    @router.post("/api/auth/logout", status_code=204, dependencies=[Depends(require_origin)])
    def logout(
        response: Response, request: Request,
        db: Annotated[Session, Depends(database)],
        login: Annotated[LoginSession, Depends(active_session)],
    ) -> None:
        db.delete(login)
        log_event(db, "logout", login.account_id)
        db.commit()
        response.delete_cookie(
            COOKIE, httponly=True, secure=request.url.scheme == "https" if team_origins else origin.startswith("https://"), samesite="strict"
        )

    @router.get("/api/auth/users")
    def users(
        db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> list[AccountOutput]:
        query = select(Account).order_by(Account.email)
        if team_origins:
            query = query.where(Account.email != "admin@example.test")
        return [account_output(account) for account in db.scalars(query)]


    @router.post("/api/auth/invites", status_code=201, dependencies=[Depends(require_origin)])
    def invite(data: InviteInput, request: Request, db: Annotated[Session, Depends(database)],
               admin: Annotated[Account, Depends(admin_only)]) -> dict[str, str]:
        try:
            email = normalize_email(data.email)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if email == "admin@example.test":
            raise HTTPException(422, "Use a real team email")
        account = Account(email=email, password_hash=hash_password(token_urlsafe(48)), role=data.role)
        db.add(account)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, "An account already uses that email") from exc
        token = token_urlsafe(32)
        db.add(PasswordReset(digest=sha256(token.encode()).hexdigest(), account_id=account.id,
                             expires_at=int(time()) + 86400))
        log_event(db, "account_invited", admin.id, account.id)
        db.commit()
        return {"url": f"{request.headers['origin']}/reset-password#token={token}&invite=1"}

    @router.post("/api/auth/users", status_code=201, dependencies=[Depends(require_origin)])
    def create_user(
        data: NewAccount,
        db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> AccountOutput:
        if team_origins:
            raise HTTPException(403, "Create a team invitation instead")
        account = Account(email=data.email, password_hash=hash_password(data.password),
                          role=data.role)
        db.add(account)
        try:
            db.flush()
            log_event(db, "account_created", admin.id, account.id)
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, "An account already uses that email") from exc
        return account_output(account)

    @router.post("/api/auth/reset-request", status_code=202, dependencies=[Depends(require_origin), Depends(throttle)])
    def reset_request(data: ResetRequest, db: Annotated[Session, Depends(database)]) -> None:
        email = data.email.strip().lower()
        account = db.scalar(select(Account).where(Account.email == email))
        if account is None or not account.active or (team_origins and account.email == "admin@example.test"):
            return
        token = token_urlsafe(32)
        db.add(PasswordReset(
            digest=sha256(token.encode()).hexdigest(), account_id=account.id,
            expires_at=int(time()) + RESET_SECONDS,
        ))
        log_event(db, "password_reset_requested", subject_id=account.id)
        db.commit()
        send_reset(account.email, token)

    @router.post("/api/auth/reset-password", status_code=204, dependencies=[Depends(require_origin), Depends(throttle)])
    def reset_password(data: ResetInput, db: Annotated[Session, Depends(database)]) -> None:
        if team_origins and (len(data.password.strip()) < 15 or len(set(data.password)) < 5):
            raise HTTPException(422, "Use a passphrase of at least 15 characters with 5 distinct characters")
        digest = sha256(data.token.encode()).hexdigest()
        account_id = db.scalar(select(PasswordReset.account_id).where(
            PasswordReset.digest == digest, PasswordReset.expires_at > int(time())
        ))
        if account_id is None:
            raise HTTPException(400, "Reset link is invalid or expired")
        account = db.scalar(select(Account).where(Account.id == account_id).with_for_update())
        used_token = db.scalar(
            delete(PasswordReset).where(
                PasswordReset.digest == digest, PasswordReset.expires_at > int(time())
            ).returning(PasswordReset.digest)
        )
        if used_token is None or account is None or not account.active:
            raise HTTPException(400, "Reset link is invalid or expired")
        account.password_hash = hash_password(data.password)
        db.execute(delete(LoginSession).where(LoginSession.account_id == account_id))
        db.execute(delete(PasswordReset).where(PasswordReset.account_id == account_id))
        log_event(db, "password_reset", subject_id=account_id)
        db.commit()

    @router.delete("/api/candidates/{candidate_id}", status_code=204,
                   dependencies=[Depends(require_origin)])
    def delete_candidate(
        candidate_id: UUID, db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> None:
        candidate = candidate_for_purge(db, candidate_id)
        if candidate is None:
            raise HTTPException(404, "Candidate not found")
        purge_candidate(db, candidate)
        log_event(db, "candidate_deleted", admin.id, candidate_id)
        db.commit()

    @router.get("/api/settings/audit")
    def audit_events(
        db: Annotated[Session, Depends(database)], admin: Annotated[Account, Depends(admin_only)],
    ) -> list[dict[str, object]]:
        return [{"id": event.id, "action": event.action, "actor_id": event.actor_id,
                 "subject_id": event.subject_id, "occurred_at": event.occurred_at}
                for event in db.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc())
                                        .limit(100))]

    @router.get("/api/settings/privacy")
    def privacy(
        db: Annotated[Session, Depends(database)], admin: Annotated[Account, Depends(admin_only)],
    ) -> PrivacyInput:
        return PrivacyInput(allow_external_resume_ai=external_allowed(db))

    @router.put("/api/settings/privacy", dependencies=[Depends(require_origin)])
    def change_privacy(
        data: PrivacyInput, db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> PrivacyInput:
        settings = db.get(PrivacySettings, 1, with_for_update=True)
        if settings is None:
            settings = PrivacySettings(id=1)
            db.add(settings)
        settings.allow_external_resume_ai = data.allow_external_resume_ai
        log_event(db, "external_model_enabled" if data.allow_external_resume_ai
                  else "external_model_disabled", admin.id)
        db.commit()
        return data

    @router.get("/api/imports/status")
    def import_status(
        db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> dict[str, int]:
        return dict(db.execute(
            select(WorkItem.status, func.count()).group_by(WorkItem.status)
        ).tuples().all())

    @router.get("/api/imports/sources")
    def sources(
        db: Annotated[Session, Depends(database)], admin: Annotated[Account, Depends(admin_only)],
    ) -> list[dict[str, object]]:
        result = []
        for source in db.scalars(select(ImportSource)):
            jobs = WorkItem.kind == work_kind(source.key)
            counts = {
                status: count for status, count in db.execute(
                    select(WorkItem.status, func.count()).where(jobs).group_by(WorkItem.status))}
            candidates = db.scalars(select(Candidate).join(SourceFile).where(
                SourceFile.source_key == source.key, SourceFile.deleted_at.is_(None)
            ).distinct().limit(source.pilot_limit)).all() if not source.bulk_approved else []
            result.append({"key": source.key, "pilot_limit": source.pilot_limit,
                           "pilot_jobs": source.pilot_jobs, "bulk_approved": source.bulk_approved,
                           "ready": pilot_ready(db, source), "counts": counts,
                           "folder": db.scalar(select(WorkItem.payload["folder"].as_string()).where(
                               jobs, WorkItem.status == "running").limit(1)),
                           "candidates": [{"name": c.name, "email": c.email, "phone": c.phone,
                              "location": ", ".join(x for x in (c.city, c.state) if x),
                              "industry": c.industry, "profession": c.profession,
                              "specialty": c.specialty, "licenses": c.profile.get("licenses", []),
                              "years": c.years_experience, "uncertain": c.profile.get("uncertain", [])}
                              for c in candidates]})
        return result

    @router.post("/api/imports/sources/{source_key}/approve", dependencies=[Depends(require_origin)])
    def approve_import(
        source_key: str, db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> dict[str, bool]:
        source = db.get(ImportSource, source_key, with_for_update=True)
        if source is None:
            raise HTTPException(404, "Import source not found")
        if not source.bulk_approved:
            try:
                approve_bulk(db, source)
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
            log_event(db, "bulk_resume_import_approved", admin.id)
            db.commit()
        return {"bulk_approved": True}

    @router.get("/api/imports/failures")
    def import_failures(
        db: Annotated[Session, Depends(database)], admin: Annotated[Account, Depends(admin_only)],
    ) -> list[dict[str, object]]:
        items = db.scalars(select(WorkItem).where(WorkItem.status == "failed")
                           .order_by(WorkItem.available_at.desc()))
        return [{"id": item.id, "document": item.payload.get("item_id"), "error": item.last_error}
                for item in items]

    @router.post("/api/imports/failures/{item_id}/retry", dependencies=[Depends(require_origin)])
    def retry_import(
        item_id: UUID, db: Annotated[Session, Depends(database)],
        admin: Annotated[Account, Depends(admin_only)],
    ) -> dict[str, str]:
        item = db.get(WorkItem, item_id, with_for_update=True)
        if item is None or item.status != "failed":
            raise HTTPException(404, "Failed import item not found")
        item.status = "queued"
        item.attempts = 0
        item.available_at = datetime.now(UTC)
        item.last_error = None
        log_event(db, "resume_retry_requested", admin.id, item_id)
        db.commit()
        return {"status": "queued"}

    router.include_router(create_candidate_router(database, current_account, require_origin))
    router.include_router(create_vacancy_router(database, current_account, require_origin))
    router.include_router(create_reports_router(database, current_account))
    router.include_router(create_candidate_activity_router(
        database, current_account, require_origin
    ))
    return router
