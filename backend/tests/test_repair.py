from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app.local_demo import seed
from app.recruitment import Candidate, SourceFile
from app.repair_profiles import repair
from app.resume_rules import parse_rules
from app.settings import make_sessions


def test_credential_is_not_a_location_or_role() -> None:
    profile = parse_rules("Taylor Example, RD\nTulsa, OK\nWork Experience\nClinical Dietitian")
    assert (profile.name, profile.city, profile.state) == ("Taylor Example", "Tulsa", "OK")
    assert (profile.industry, profile.profession) == ("Healthcare", "Dietitian")
    dated = parse_rules("Work experience\nClinical Dietitian / Nutrition Services | 2020 to 2024")
    assert dated.profession == "Dietitian"
    vague = parse_rules("Taylor Example, RD\nRN\nCollaborated with a Clinical Pharmacist")
    assert vague.state is None and vague.profession is None and "profession" in vague.uncertain
    assert parse_rules("Work experience\nMedical Assistant\nCashier").profession is None


def test_repair_preserves_edits_and_flags_conflicting_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{tmp_path.as_posix()}/test.db"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    with make_sessions(url).begin() as db:
        seed(db, "synthetic-password")
        candidate = db.scalars(select(Candidate)).first()
        assert candidate is not None
        ids = set(db.scalars(select(Candidate.id)))
        candidate.corrections = {"city": "Reviewed city", "industry": "Confirmed industry"}
        db.add(SourceFile(candidate_id=candidate.id, source_key="test", item_id="more",
                          version="1", extracted_text="Example Person\nAccountant"))
        assert repair(db)[1] > 0
        assert candidate.profession is None and "profession" in candidate.profile["uncertain"]
        assert candidate.city == "Reviewed city"
        assert candidate.industry == "Confirmed industry"
        assert set(db.scalars(select(Candidate.id))) == ids
        assert repair(db)[1] == 0

@pytest.mark.parametrize(("evidence", "expected"), [
    ("Wound care and patient assessment", "Healthcare"),
    ("Linux and network administration", "IT"),
    ("Accounts payable and general ledger", "Non-IT"),
    ("Unrecognized position", None),
    ("Python and SQL; patient care and acute care", None),
])
def test_industry_without_role(evidence: str, expected: str | None) -> None:
    profile = parse_rules("Synthetic Example\n" + evidence)
    assert profile.industry == expected
    assert profile.profession is None
    assert "profession" in profile.uncertain
