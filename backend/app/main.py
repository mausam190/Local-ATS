from collections.abc import Callable
from os import environ

from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from app.auth import create_auth_router
from app.mail import reset_sender
from app.settings import database_url, make_sessions


def create_app(
    sessions: sessionmaker[Session] | None = None,
    secret: str = "",
    origin: str = "http://127.0.0.1:8080",
    send_reset: Callable[[str, str], None] | None = None,
) -> FastAPI:
    application = FastAPI(title="Recruiting ATS")

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if sessions is not None:
        application.include_router(
            create_auth_router(sessions, secret, origin, send_reset or reset_sender(origin))
        )
    return application


url = database_url()
app = create_app(
    sessions=make_sessions(url) if url is not None else None,
    secret=environ.get("SESSION_SECRET", ""),
    origin=environ.get("ATS_ORIGIN", "http://127.0.0.1:8080").rstrip("/"),
)
