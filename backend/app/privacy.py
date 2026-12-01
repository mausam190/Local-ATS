from sqlalchemy import Boolean, Integer
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base
from app.resume_rules import CERTS, LICENSES, SKILLS, TITLES, contains


class PrivacySettings(Base):
    __tablename__ = "privacy_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    allow_external_resume_ai: Mapped[bool] = mapped_column(Boolean, default=False)


def external_allowed(db: Session) -> bool:
    settings = db.get(PrivacySettings, 1)
    return settings is not None and settings.allow_external_resume_ai


def external_resume_excerpt(source: str) -> str:
    # Reconstruct text from enumerated professional terms only. Free-form names,
    # contact information and addresses never become part of the outbound payload.
    vocabulary = {*SKILLS, *CERTS, *LICENSES, *TITLES}
    return "\n".join(term for term in sorted(vocabulary) if contains(source, term))
