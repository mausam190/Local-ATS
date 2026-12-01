from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from docx import Document
from sqlalchemy import select

from app.connectors import LocalFolderConnector
from app.imports import ImportSource, approve_bulk, plan_sync
from app.llm import DisabledProvider
from app.recruitment import Candidate, SourceFile
from app.settings import make_sessions
from app.worker import run_queue


def test_local_pilot_gate_and_full_resync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "resumes"
    root.mkdir()
    for index, name in enumerate(("Synthetic Recruit", "Another Recruit")):
        document = Document()
        for line in (name, f"person{index}@example.test", "Dallas, TX", "Licensed Vocational Nurse",
                     "Work experience", "Acute Care and Epic", "Licenses", "LVN"):
            document.add_paragraph(line)
        document.save(root / f"unrelated_{index}.docx")

    url = f"sqlite:///{(tmp_path / 'imports.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    sessions = make_sessions(url)
    source = LocalFolderConnector(root)
    with sessions.begin() as db:
        state = ImportSource(key="test", pilot_limit=1, pilot_jobs=0, bulk_approved=False)
        db.add(state)
        (root / "empty-pilot").mkdir(exist_ok=True)
        with pytest.raises(RuntimeError, match="no supported resume files"):
            plan_sync(db, state, source, "empty-pilot")
        assert plan_sync(db, state, source).queued == 1
        with pytest.raises(ValueError, match="Complete the pilot"):
            approve_bulk(db, state)

    assert run_queue(sessions, "test", source, DisabledProvider())
    assert not run_queue(sessions, "test", source, DisabledProvider())
    with sessions.begin() as db:
        state = db.get(ImportSource, "test")
        assert state is not None
        candidate = db.scalar(select(Candidate))
        assert candidate is not None
        assert candidate.name == "Synthetic Recruit"
        assert candidate.profile["licenses"] == ["LVN"]
        assert plan_sync(db, state, source).queued == 0
        approve_bulk(db, state)
        assert plan_sync(db, state, source).queued == 1

    assert run_queue(sessions, "test", source, DisabledProvider())
    (root / "unrelated_0.docx").unlink()
    with sessions.begin() as db:
        state = db.get(ImportSource, "test")
        assert state is not None
        assert plan_sync(db, state, source).deleted == 1
        removed = db.scalar(select(SourceFile).where(SourceFile.item_id == "unrelated_0.docx"))
        assert removed is not None and removed.extracted_text is None
