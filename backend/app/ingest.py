from hashlib import file_digest
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.candidates import refresh_search_text
from app.connectors import ResumeConnector, ResumeItem, temporary_resume
from app.llm import LLMProvider
from app.recruitment import Candidate, SourceFile
from app.resume_ai import enrich_resume
from app.resume_rules import ParsedResume, parse_rules
from app.resume_text import ExtractionError, read_resume_text
from app.semantic import index_embeddings


def document_hash(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def ingest(
    db: Session, connector: ResumeConnector, file_id: UUID, item: ResumeItem,
    provider: LLMProvider | None = None,
) -> bool:
    file = db.get(SourceFile, file_id)
    if file is None or file.version != item.version or file.deleted_at is not None:
        return False
    old_hash = file.content_hash
    with temporary_resume(connector, item) as path:
        digest = document_hash(path)
        if old_hash == digest:
            return False
        text = read_resume_text(path)
    if not text:
        raise ExtractionError("Document did not contain readable text")
    parsed = parse_rules(text)
    if provider is not None:
        parsed = enrich_resume(db, provider, text, digest, parsed)
    current = db.scalar(
        select(SourceFile).where(SourceFile.id == file_id)
        .with_for_update().execution_options(populate_existing=True)
    )
    if current is None or current.version != item.version or current.deleted_at is not None:
        return False
    candidate = db.get(Candidate, current.candidate_id) if current.candidate_id else None
    if candidate is None:
        candidate = find_existing(db, parsed, digest)
    if candidate is None:
        candidate = Candidate()
        db.add(candidate)
        db.flush()
    update_profile(candidate, parsed)
    current.candidate_id = candidate.id
    current.content_hash = digest
    current.extracted_text = text
    refresh_search_text(db, candidate)
    if provider is not None:
        index_embeddings(db, provider, current, candidate, text)
    return True


def update_profile(candidate: Candidate, parsed: ParsedResume) -> None:
    parsed_values = parsed.model_dump()
    if previous := candidate.profile.get("previous_industry"):
        parsed_values["previous_industry"] = previous
    candidate.profile = parsed_values
    values = {**parsed_values, **candidate.corrections}
    for name in ("name", "email", "phone", "city", "state", "industry", "profession", "specialty",
                 "years_experience"):
        setattr(candidate, name, values[name])


def find_existing(db: Session, parsed: ParsedResume, digest: str) -> Candidate | None:
    exact_file = db.scalar(select(Candidate).join(
        SourceFile, SourceFile.candidate_id == Candidate.id
    ).where(SourceFile.content_hash == digest, SourceFile.deleted_at.is_(None)).limit(1))
    if exact_file is not None:
        return exact_file
    if parsed.email:
        matching_email = db.scalars(select(Candidate).where(Candidate.email == parsed.email)
                                     .limit(2)).all()
        if len(matching_email) == 1:
            return matching_email[0]
    if parsed.phone and parsed.name:
        matching_phone = db.scalars(select(Candidate).where(
            Candidate.phone == parsed.phone, func.lower(Candidate.name) == parsed.name.lower(),
        ).limit(2)).all()
        if len(matching_phone) == 1:
            return matching_phone[0]
    return None
