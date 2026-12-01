from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, Integer, String, Text, and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base


class WorkItem(Base):
    __tablename__ = "work_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(255), unique=True)
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    lease_token: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


def enqueue(db: Session, key: str, kind: str, payload: dict[str, Any]) -> UUID:
    try:
        with db.begin_nested():
            work = WorkItem(key=key, kind=kind, payload=payload, available_at=datetime.now(UTC))
            db.add(work)
            db.flush()
            return work.id
    except IntegrityError:
        existing = db.scalar(select(WorkItem.id).where(WorkItem.key == key))
        if existing is None:
            raise
        return existing


def claim(
    db: Session,
    kind: str,
    now: datetime,
    *,
    lease: timedelta = timedelta(minutes=10),
    max_attempts: int = 5,
) -> WorkItem | None:
    eligible = or_(
        and_(WorkItem.status == "queued", WorkItem.available_at <= now),
        and_(WorkItem.status == "running", WorkItem.lease_until <= now),
    )
    db.execute(
        update(WorkItem).where(WorkItem.kind == kind, eligible, WorkItem.attempts >= max_attempts)
        .values(status="failed", lease_token=None, lease_until=None, last_error="Attempts exhausted")
    )
    item = db.scalar(
        select(WorkItem).where(WorkItem.kind == kind, eligible, WorkItem.attempts < max_attempts)
        .order_by(WorkItem.payload["folder"].as_string(), WorkItem.available_at, WorkItem.id).limit(1).with_for_update(skip_locked=True)
    )
    if item is not None:
        item.status = "running"
        item.attempts += 1
        item.lease_token = uuid4()
        item.lease_until = now + lease
        db.flush()
    return item


def finish(
    db: Session,
    item_id: UUID,
    token: UUID,
    now: datetime,
    *,
    error: str | None = None,
    max_attempts: int = 5,
) -> bool:
    item = db.scalar(
        select(WorkItem)
        .where(WorkItem.id == item_id, WorkItem.status == "running",
               WorkItem.lease_token == token, WorkItem.lease_until > now)
        .with_for_update()
    )
    if item is None:
        return False
    item.lease_token = None
    item.lease_until = None
    item.last_error = error
    if error is None:
        item.status = "done"
    elif item.attempts >= max_attempts:
        item.status = "failed"
    else:
        item.status = "queued"
        item.available_at = now + timedelta(seconds=min(15 * 2 ** (item.attempts - 1), 900))
    db.flush()
    return True
