from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from app.accounts import Account
from app.local_demo import seed
from app.passwords import verify_password
from app.recruitment import Candidate
from app.settings import make_sessions


def test_restarting_preserves_demo_and_admin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{(tmp_path / 'demo.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    sessions = make_sessions(url)
    with sessions.begin() as db:
        seed(db, "original-demo-password")
    with sessions.begin() as db:
        seed(db, "different-password")
        assert db.scalar(select(func.count()).select_from(Candidate)) == 3
        admin = db.scalars(select(Account)).one()
        assert verify_password("original-demo-password", admin.password_hash)
