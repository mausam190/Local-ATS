"""Native Windows demo entry point. All fixtures are fictional."""
from os import environ
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts import Account, AuditEvent, Role
from app.auth import log_event
from app.connectors import LocalFolderConnector
from app.ingest import ingest
from app.passwords import hash_password
from app.recruitment import SourceFile
from app.settings import make_sessions

EMAIL = "admin@example.test"


def seed(db: Session, password: str) -> None:
    if environ.get("TEAM_MODE", "0").lower() in {"1", "true"}:
        raise RuntimeError("Demo seeding is disabled in team mode")
    if db.scalar(select(Account.id).where(Account.role == Role.ADMIN)) is None:
        admin = Account(email=EMAIL, role=Role.ADMIN, password_hash=hash_password(password))
        db.add(admin)
        db.flush()
        log_event(db, "admin_bootstrapped", subject_id=admin.id)
    if db.scalar(select(AuditEvent.id).where(AuditEvent.action == "local_demo_seeded")):
        return
    profiles = [
        ("Synthetic Avery", "Licensed Vocational Nurse", "Dallas, TX", "Wound Care, BLS"),
        ("Synthetic Blair", "Clinical Pharmacist", "Tulsa, OK", "Epic, IV Therapy"),
        ("Synthetic Casey", "Software Engineer", "Austin, TX", "Python, SQL"),
    ]
    with TemporaryDirectory() as folder:
        root = Path(folder)
        connector = LocalFolderConnector(root)
        for index, (name, title, city, skills) in enumerate(profiles):
            doc = Document()
            for line in (name, f"demo{index}@example.test", title, city, "Skills", skills):
                doc.add_paragraph(line)
            doc.save(str(root / f"demo-{index}.docx"))
        for item in connector.discover().items:
            source = SourceFile(source_key="local-demo", item_id=item.item_id, version=item.version)
            db.add(source)
            db.flush()
            ingest(db, connector, source.id, item)
    log_event(db, "local_demo_seeded")


def web() -> FastAPI:
    from app.main import app

    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    @app.get("/reset-password", include_in_schema=False)
    def reset_page() -> FileResponse:
        return FileResponse(dist / "index.html")

    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app


if __name__ == "__main__":
    with make_sessions(environ["DATABASE_URL"]).begin() as session:
        seed(session, input())
