from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.queue import claim, enqueue, finish
from app.settings import make_sessions


def test_queue_recovers_expired_lease_and_isolates_failed_item(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{(tmp_path / 'work.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    sessions = make_sessions(url)
    start = datetime.now(UTC) + timedelta(seconds=1)
    with sessions.begin() as db:
        first_id = enqueue(db, "source-one/version-1", "sync", {"item": "one"})
        assert enqueue(db, "source-one/version-1", "sync", {"item": "one"}) == first_id
        second_id = enqueue(db, "source-two/version-1", "sync", {"item": "two"})

    with sessions.begin() as db:
        first = claim(db, "sync", start, lease=timedelta(seconds=1))
        assert first is not None and first.lease_token is not None
        assert first.id == first_id
        old_token = first.lease_token

    recovered_time = start + timedelta(seconds=2)
    with sessions.begin() as db:
        recovered = claim(db, "sync", recovered_time)
        assert recovered is not None and recovered.lease_token is not None
        assert recovered.id == first_id
        assert recovered.attempts == 2
        assert not finish(db, first_id, old_token, recovered_time)
        assert finish(db, first_id, recovered.lease_token, recovered_time, error="Failed",
                      max_attempts=2)
        second = claim(db, "sync", recovered_time)
        assert second is not None and second.lease_token is not None and second.id == second_id
        assert finish(db, second_id, second.lease_token, recovered_time)
        assert claim(db, "sync", recovered_time) is None
