from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.accounts import Account, Role
from app.main import create_app
from app.passwords import hash_password
from app.settings import make_sessions
from app.sqlite_backup import backup, restore_test


def test_tailnet_boundaries_invitation_and_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "live.sqlite3"
    url = f"sqlite:///{source.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    sessions = make_sessions(url)
    password = "synthetic-admin-passphrase"
    with sessions.begin() as db:
        for email in ("owner@team.test", "admin@example.test"):
            db.add(Account(email=email, password_hash=hash_password(password), role=Role.ADMIN))
    origins = frozenset(("http://100.70.1.2:8080", "http://ats-host:8080"))
    app = create_app(sessions, token_urlsafe(40), team_origins=origins)
    origin = "http://ats-host:8080"
    headers = {"Origin": origin}
    login = {"email": "owner@team.test", "password": password}
    with TestClient(app, base_url=origin, client=("192.168.1.12", 5012)) as lan:
        assert lan.get("/api/health").status_code == 403
    with TestClient(app, base_url=origin, client=("100.100.1.2", 5020)) as c:
        assert c.get("/api/health", headers={"Host": "untrusted-host"}).status_code == 403
        assert c.post("/api/auth/login", headers={"Origin": "http://other"}, json=login).status_code == 403
        assert c.post("/api/auth/login", headers=headers, json={**login, "email": "admin@example.test"}).status_code == 401
        assert c.post("/api/auth/login", headers=headers, json=login).status_code == 200
        invite = c.post("/api/auth/invites", headers=headers, json={"email": "join@team.test"})
        assert invite.status_code == 201
        token = parse_qs(urlsplit(invite.json()["url"]).fragment)["token"][0]
        reset = {"token": token, "password": "123456789012"}
        assert c.post("/api/auth/reset-password", headers=headers, json=reset).status_code == 422
        reset["password"] = "synthetic-recruiter-passphrase"
        assert c.post("/api/auth/reset-password", headers=headers, json=reset).status_code == 204
        assert c.post("/api/auth/reset-password", headers=headers, json=reset).status_code == 400
        recruiter = {"email": "join@team.test", "password": reset["password"]}
        assert c.post("/api/auth/login", headers=headers, json=recruiter).json()["role"] == "recruiter"
        assert c.post("/api/auth/invites", headers=headers, json={"email":"another@team.test"}).status_code == 403
        for _ in range(31):
            response = c.post("/api/auth/login", headers=headers, json={})
        assert response.status_code == 429
    snapshot = backup(source, tmp_path / "daily backups")
    restore_test(snapshot)

@pytest.mark.parametrize("existing", [True, False])
def test_team_admin_recovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, existing: bool) -> None:
    from sqlalchemy import select

    from app.bootstrap_admin import main

    url = f"sqlite:///{(tmp_path / 'recovery.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("TEAM_MODE", "1")
    command.upgrade(Config("alembic.ini"), "head")
    sessions = make_sessions(url)
    email = "owner@team.test"
    old = "previous-demo-passphrase"
    with sessions.begin() as db:
        db.add(Account(email="admin@example.test", role=Role.ADMIN, password_hash=hash_password(old)))
        if existing:
            db.add(Account(email=email, role=Role.RECRUITER, active=False, password_hash=hash_password(old)))
    monkeypatch.setattr("builtins.input", lambda _: email.upper())
    for weak in ("aB2!x", "a" * 20):
        monkeypatch.setattr("app.bootstrap_admin.getpass", lambda _, value=weak: value)
        with pytest.raises(SystemExit):
            main(reset=True)
    password = "new-synthetic-passphrase"
    monkeypatch.setattr("app.bootstrap_admin.getpass", lambda _: password)
    main(reset=True)
    with sessions() as db:
        assert db.scalar(select(Account.active).where(Account.email == "admin@example.test")) is False
    origin = "http://ats-host:8080"
    app = create_app(sessions, token_urlsafe(40), team_origins=frozenset({origin}))
    with TestClient(app, base_url=origin, client=("127.0.0.1", 5000)) as client:
        response = client.post("/api/auth/login", headers={"Origin": origin}, json={"email": email, "password": password})
        assert response.status_code == 200
        assert response.json()["role"] == "admin"
