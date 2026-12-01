from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.recruitment import Candidate, SourceFile
from app.resume_ai import ModelCache
from app.semantic import remove_embeddings


def purge_candidate(db: Session, candidate: Candidate) -> None:
    identifiers: set[str] = set()
    for source in db.scalars(select(SourceFile).where(SourceFile.candidate_id == candidate.id)):
        if source.content_hash:
            identifiers.add(source.content_hash)
        source.candidate_id = None
        source.content_hash = None
        source.extracted_text = None
        source.original_url = None
        source.deleted_at = datetime.now(UTC)
        source.suppressed = True
        remove_embeddings(db, source)
    if identifiers:
        for item in db.scalars(select(ModelCache).where(ModelCache.document_hash.in_(identifiers))):
            db.delete(item)
    db.delete(candidate)


def candidate_for_purge(db: Session, candidate_id: UUID) -> Candidate | None:
    return db.get(Candidate, candidate_id, with_for_update=True)
