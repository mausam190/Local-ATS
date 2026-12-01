from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from sqlalchemy import Boolean, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.candidates import refresh_search_text
from app.connectors import LocalFolderConnector, ResumeConnector
from app.database import Base
from app.queue import WorkItem, enqueue
from app.recruitment import Candidate, SourceFile
from app.semantic import remove_embeddings


def work_kind(source_key: str) -> str:
    return "resume:" + source_key[:56]


class ImportSource(Base):
    __tablename__ = "import_sources"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    cursor: Mapped[str | None] = mapped_column(Text)
    pilot_limit: Mapped[int] = mapped_column(Integer)
    bulk_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    pilot_jobs: Mapped[int] = mapped_column(Integer, default=0)


@dataclass(frozen=True)
class ImportProgress:
    queued: int
    unchanged: int
    deleted: int


def plan_sync(db: Session, source: ImportSource, connector: ResumeConnector,
              pilot_folder: str | None = None) -> ImportProgress:
    pilot = not source.bulk_approved
    if pilot and pilot_folder and isinstance(connector, LocalFolderConnector):
        discovery = connector.discover_folder(connector.root / pilot_folder)
        if not discovery.items:
            raise RuntimeError("Pilot contains no supported resume files. Check folder access and sync.")
    else:
        discovery = connector.discover(None if pilot else source.cursor)
    items = discovery.items
    if pilot:
        items = tuple(item for item in items if not item.deleted)[:source.pilot_limit]

    documents = {
        file.item_id: file for file in db.scalars(
            select(SourceFile).where(SourceFile.source_key == source.key)
        )
    }
    queued = unchanged = deleted = 0
    seen = set()
    for item in items:
        seen.add(item.item_id)
        file = documents.get(item.item_id)
        if file is not None and file.suppressed:
            continue
        if item.deleted:
            if file is not None and file.deleted_at is None:
                mark_deleted(db, file)
                deleted += 1
            continue
        if file is None:
            file = SourceFile(source_key=source.key, item_id=item.item_id, version=item.version)
            db.add(file)
            db.flush()
        elif file.version == item.version and file.deleted_at is None:
            file.original_url = item.web_url
            unchanged += 1
            continue
        restored = file.deleted_at
        file.version = item.version
        file.original_url = item.web_url
        file.deleted_at = None
        revision_key = f"{file.id}:{item.version}:{restored or ''}"
        payload: dict[str, Any] = {
            "file_id": str(file.id), "item_id": item.item_id,
            "name": item.name, "version": item.version, "cloud_only": item.cloud_only,
            "folder": item.item_id.rpartition("/")[0],
        }
        enqueue(db, sha256(revision_key.encode()).hexdigest(), work_kind(source.key), payload)
        queued += 1

    if not pilot and discovery.complete_snapshot:
        for item_id, file in documents.items():
            if item_id not in seen and file.deleted_at is None:
                mark_deleted(db, file)
                deleted += 1
    if pilot:
        source.pilot_jobs += queued
    else:
        source.cursor = discovery.cursor
    return ImportProgress(queued, unchanged, deleted)


def mark_deleted(db: Session, file: SourceFile) -> None:
    file.deleted_at = datetime.now(UTC)
    file.content_hash = None
    file.extracted_text = None
    file.original_url = None
    remove_embeddings(db, file)
    if file.candidate_id and (candidate := db.get(Candidate, file.candidate_id)):
        refresh_search_text(db, candidate)


def pilot_ready(db: Session, source: ImportSource) -> bool:
    statuses = set(db.scalars(select(WorkItem.status).where(
        WorkItem.kind == work_kind(source.key)).distinct()))
    return source.pilot_jobs > 0 and "done" in statuses and not statuses.intersection({"queued", "running"})


def approve_bulk(db: Session, source: ImportSource) -> None:
    if not pilot_ready(db, source):
        raise ValueError("Complete the pilot before approving the bulk import")
    source.bulk_approved = True
