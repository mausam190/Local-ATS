from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe

import pytest
from alembic import command
from alembic.config import Config
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.accounts import Account, AuditEvent, Role
from app.main import create_app
from app.passwords import hash_password
from app.settings import make_sessions

ORIGIN = "http://ats.test"
PASSWORD = "synthetic-test-passphrase"


@pytest.fixture
def application(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, sessionmaker[Session], list[str]]]:
    url = f"sqlite:///{(tmp_path / 'auth.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    sessions = make_sessions(url)
    with sessions.begin() as db:
        db.add(Account(email="admin@example.test", role=Role.ADMIN,
                       password_hash=hash_password(PASSWORD)))
    messages: list[str] = []
    app = create_app(sessions, token_urlsafe(48), ORIGIN, lambda _, token: messages.append(token))
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, sessions, messages


def sign_in(client: TestClient, email: str, password: str = PASSWORD) -> None:
    response = client.post("/api/auth/login", json={"email": email, "password": password},
                           headers={"Origin": ORIGIN})
    assert response.status_code == 200, response.text
    assert "httponly" in response.headers["set-cookie"].lower()


def test_admin_adds_recruiter_and_recruiter_cannot_create_accounts(
    application: tuple[TestClient, sessionmaker[Session], list[str]]
) -> None:
    client, sessions, _ = application
    assert client.get("/api/auth/me").status_code == 401
    sign_in(client, "ADMIN@EXAMPLE.TEST")
    request = {"email": "recruiter@example.test", "password": PASSWORD}
    assert client.post("/api/auth/users", json=request).status_code == 403
    assert client.post("/api/auth/users", json=request, headers={"Origin": ORIGIN}).status_code == 201
    assert client.post("/api/auth/users", json=request, headers={"Origin": ORIGIN}).status_code == 409
    sign_in(client, request["email"])
    assert client.get("/api/auth/me").json()["role"] == "recruiter"
    assert client.post("/api/auth/users", json=request, headers={"Origin": ORIGIN}).status_code == 403
    assert client.post("/api/auth/logout", headers={"Origin": ORIGIN}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    with sessions() as db:
        assert set(db.scalars(select(AuditEvent.action))) == {"login", "account_created", "logout"}


def test_password_reset_is_single_use_and_revokes_existing_sessions(
    application: tuple[TestClient, sessionmaker[Session], list[str]]
) -> None:
    client, _, messages = application
    sign_in(client, "admin@example.test")
    headers = {"Origin": ORIGIN}
    for email in ("missing@example.test", "admin@example.test"):
        response = client.post("/api/auth/reset-request", json={"email": email}, headers=headers)
        assert response.status_code == 202
    assert len(messages) == 1
    new_password = "different-synthetic-password"
    payload = {"token": messages[0], "password": new_password}
    assert client.post("/api/auth/reset-password", json=payload, headers=headers).status_code == 204
    assert client.post("/api/auth/reset-password", json=payload, headers=headers).status_code == 400
    assert client.get("/api/auth/me").status_code == 401
    response = client.post("/api/auth/login", headers=headers,
                           json={"email": "admin@example.test", "password": PASSWORD})
    assert response.status_code == 401
    sign_in(client, "admin@example.test", new_password)


def test_recruiting_flow_and_confidential_fields(
    application: tuple[TestClient, sessionmaker[Session], list[str]]
) -> None:
    client, _, _ = application
    headers = {"Origin": ORIGIN}
    assert client.get("/api/candidates").status_code == 401
    assert client.get("/api/reports/export").status_code == 401
    sign_in(client, "admin@example.test")
    privacy = client.get("/api/settings/privacy")
    assert privacy.json() == {"allow_external_resume_ai": False}

    document = Document()
    for line in ("Sample Professional", "sample@example.test", "Tulsa, OK",
                 "Clinical Pharmacist", "Employment", "Inpatient Clinical Pharmacist 2013-2017",
                 "Acute Care Pharmacist 2020-2025", "Acute Care, Epic", "Certifications",
                 "IV Certification"):
        document.add_paragraph(line)
    payload = BytesIO()
    document.save(payload)
    response = client.post("/api/candidates/upload", headers=headers, files={
        "file": ("document.docx", payload.getvalue(),
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    })
    assert response.status_code == 201, response.text
    candidate_id = response.json()["candidate_id"]
    detail_path = f"/api/candidates/{candidate_id}"
    assert "text" not in client.get(detail_path).json()["sources"][0]
    assert "Epic" in client.get(detail_path, params={"include_resume_text": True}).json()["sources"][0]["text"]
    boolean = '("Pharmacist" OR "Clinical Pharmacist") AND ("Inpatient" OR "Acute Care") AND "Epic"'
    assert client.get("/api/candidates", params={"q": boolean}).json()["total"] == 1
    assert client.get("/api/candidates", params={"q": "("}).status_code == 422
    natural = client.post("/api/searches/interpret", headers=headers, json={
        "text": "Find inpatient pharmacists in Oklahoma or Kansas with acute care and Epic"
    })
    assert set(natural.json()["filters"]["state"].split(",")) == {"OK", "KS"}

    job_result = client.post("/api/jobs", headers=headers, json={
        "title": "Clinical Pharmacist", "client": "Confidential Client",
        "requirements": [{"text": "Epic", "mandatory": True},
                         {"text": "Meditech", "mandatory": False}],
    })
    assert job_result.status_code == 201, job_result.text
    job_id = job_result.json()["id"]
    assert job_result.json()["client"] == "Confidential Client"
    assert client.get(f"/api/jobs/{job_id}/matches").json()[0]["requirements"] == [
        {"text": "Epic", "mandatory": True, "status": "met", "evidence": "Acute Care, Epic"},
        {"text": "Meditech", "mandatory": False, "status": "unverified", "evidence": None},
    ]
    screen = client.get(f"/api/jobs/{job_id}/screen/{candidate_id}").json()
    assert any("gap" in finding["kind"] for finding in screen["findings"])
    assert client.post(f"/api/jobs/{job_id}/matches/{candidate_id}/override", headers=headers,
                       json={"assessment": "hold", "reason": "Confirm license"}).status_code == 200

    added = client.post(f"/api/jobs/{job_id}/applications", headers=headers,
                        json={"candidate_id": candidate_id})
    assert added.status_code == 201
    application_id = added.json()["id"]
    stages = client.get(f"/api/jobs/{job_id}/pipeline").json()
    submitted = next(stage for stage in stages if stage["name"] == "Submitted")
    result = client.patch(f"/api/jobs/{job_id}/applications/{application_id}", headers=headers,
                          json={"stage_id": submitted["id"]})
    assert result.status_code == 200
    interview = client.patch(f"/api/jobs/{job_id}/applications/{application_id}/interview",
                             headers=headers, json={"interview_at": "2090-02-01T15:00:00Z"})
    assert interview.status_code == 200
    assert client.get("/api/dashboard").json()["upcoming_interviews"][0]["candidate_id"] == candidate_id
    assert client.post(f"/api/candidates/{candidate_id}/notes", headers=headers,
                       json={"body": "Confirm license"}).status_code == 201
    assert client.get(f"/api/candidates/{candidate_id}/activity").json()["notes"][0]["body"]
    assert client.get("/api/reports").json()["milestones"]["submitted"] == 1
    assert client.get("/api/reports/export?format=csv").text.startswith("title,status")
    assert client.get("/api/reports/export?format=xlsx").content.startswith(b"PK")

    recruiter = {"email": "recruiter@example.test", "password": PASSWORD}
    assert client.post("/api/auth/users", headers=headers, json=recruiter).status_code == 201
    sign_in(client, recruiter["email"])
    assert "client" not in client.get(f"/api/jobs/{job_id}").json()
    assert client.get("/api/settings/privacy").status_code == 403
    assert client.get("/api/imports/status").status_code == 403

    assert client.delete(f"/api/candidates/{candidate_id}", headers=headers).status_code == 403
    sign_in(client, "admin@example.test")
    assert client.delete(f"/api/candidates/{candidate_id}", headers=headers).status_code == 204
    assert client.get(f"/api/candidates/{candidate_id}").status_code == 404
    assert any(event["action"] == "candidate_deleted"
               for event in client.get("/api/settings/audit").json())
