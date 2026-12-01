from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.accounts import Account
from app.connectors import MAX_RESUME_BYTES, LocalFolderConnector, supported
from app.ingest import ingest
from app.recruitment import Activity, Application, Candidate, Note, SourceFile
from app.resume_text import ExtractionError


class NoteInput(BaseModel):
    body: str = Field(min_length=1, max_length=10000)
    application_id: UUID | None = None
    due_at: datetime | None = None


def create_candidate_activity_router(
    database: Callable[[], Iterator[Session]],
    current_account: Callable[..., Account],
    require_origin: Callable[..., None],
) -> APIRouter:
    router = APIRouter(prefix="/api")
    db_dep = Depends(database)
    account_dep = Depends(current_account)
    write_guard = [Depends(require_origin)]

    @router.post("/candidates/upload", status_code=201, dependencies=write_guard)
    def upload(
        file: UploadFile, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        name = file.filename or ""
        if not supported(name):
            raise HTTPException(422, "Select a supported resume document")
        if file.size is not None and file.size > MAX_RESUME_BYTES:
            raise HTTPException(413, "Resume exceeds the document size limit")
        suffix = Path(name).suffix.lower()
        with TemporaryDirectory(prefix="ats-upload-") as folder:
            path = Path(folder) / f"input{suffix}"
            try:
                with path.open("wb") as target:
                    total = 0
                    while chunk := file.file.read(65536):
                        total += len(chunk)
                        if total > MAX_RESUME_BYTES:
                            raise HTTPException(413, "Resume exceeds the document size limit")
                        target.write(chunk)
            finally:
                file.file.close()
            connector = LocalFolderConnector(path.parent)
            item, = connector.discover().items
            source = SourceFile(source_key="manual", item_id=str(uuid4()), version=item.version)
            db.add(source)
            db.flush()
            try:
                ingest(db, connector, source.id, item)
            except (ExtractionError, OSError, ValueError) as exc:
                raise HTTPException(422, "Could not read the resume document") from exc
            if source.candidate_id is None:
                raise HTTPException(422, "Could not add the resume to a candidate")
            db.add(Activity(candidate_id=source.candidate_id, actor_id=account.id,
                            kind="manual_resume_upload"))
            db.commit()
            return {"candidate_id": source.candidate_id}

    @router.get("/candidates/{candidate_id}/activity")
    def activities(
        candidate_id: UUID, db: Annotated[Session, db_dep], account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        if db.get(Candidate, candidate_id) is None:
            raise HTTPException(404, "Candidate not found")
        notes = db.scalars(select(Note).where(Note.candidate_id == candidate_id)
                           .order_by(Note.created_at.desc()).limit(100))
        events = db.scalars(select(Activity).where(Activity.candidate_id == candidate_id)
                            .order_by(Activity.created_at.desc()).limit(100))
        return {
            "notes": [{"id": note.id, "body": note.body, "due_at": note.due_at,
                       "created_at": note.created_at} for note in notes],
            "events": [{"id": event.id, "kind": event.kind, "details": event.details,
                        "created_at": event.created_at} for event in events],
        }

    @router.post("/candidates/{candidate_id}/notes", status_code=201, dependencies=write_guard)
    def add_note(
        candidate_id: UUID, data: NoteInput, db: Annotated[Session, db_dep],
        account: Annotated[Account, account_dep],
    ) -> dict[str, Any]:
        candidate = db.get(Candidate, candidate_id)
        if candidate is None:
            raise HTTPException(404, "Candidate not found")
        if data.application_id:
            application = db.get(Application, data.application_id)
            if application is None or application.candidate_id != candidate_id:
                raise HTTPException(404, "Application not found")
        note = Note(candidate_id=candidate_id, author_id=account.id, **data.model_dump())
        db.add(note)
        db.add(Activity(candidate_id=candidate_id, actor_id=account.id,
                        application_id=data.application_id,
                        kind="reminder_added" if data.due_at else "note_added"))
        db.commit()
        return {"id": note.id, "body": note.body, "due_at": note.due_at}

    return router
