from collections.abc import Callable
from ipaddress import ip_address, ip_network
from os import environ
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from sqlalchemy.orm import Session, sessionmaker
from starlette.middleware.base import RequestResponseEndpoint

from app.auth import create_auth_router
from app.mail import reset_sender
from app.settings import database_url, make_sessions


def create_app(
    sessions: sessionmaker[Session] | None = None,
    secret: str = "",
    origin: str = "http://127.0.0.1:8080",
    send_reset: Callable[[str, str], None] | None = None,
    team_origins: frozenset[str] = frozenset(),
) -> FastAPI:
    application = FastAPI(title="Recruiting ATS")

    if team_origins:
        tailnet = ip_network("100.64.0.0/10")
        hosts = {urlsplit(value).netloc.lower() for value in team_origins}

        @application.middleware("http")
        async def restrict_team(request: Request, call_next: RequestResponseEndpoint) -> Response:
            try:
                peer = ip_address(request.client.host if request.client else "")
            except ValueError:
                return Response(status_code=403)
            if not (peer.is_loopback or peer in tailnet):
                return Response(status_code=403)
            # Uvicorn supplies the actual receiving socket address separately from Host.
            local = request.scope.get("server")
            if local:
                try:
                    address = ip_address(local[0])
                except ValueError:
                    address = None
                if address and not (address.is_loopback or address in tailnet):
                    return Response(status_code=403)
            if request.headers.get("host", "").lower() not in hosts:
                return Response(status_code=403)
            return await call_next(request)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    if sessions is not None:
        application.include_router(
            create_auth_router(sessions, secret, origin, send_reset or reset_sender(origin), team_origins)
        )
    return application


url = database_url()
team_origins = frozenset(filter(None, environ.get("ATS_TEAM_ORIGINS", "").split(",")))
team = environ.get("TEAM_MODE", "0").lower() in {"true", "1"}
if team and not team_origins:
    raise RuntimeError("Team mode requires trusted Tailscale origins")
app = create_app(
    team_origins=team_origins if team else frozenset(),
    sessions=make_sessions(url) if url is not None else None,
    secret=environ.get("SESSION_SECRET", ""),
    origin=environ.get("ATS_ORIGIN", "http://127.0.0.1:8080").rstrip("/"),
)
