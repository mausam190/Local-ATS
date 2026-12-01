from os import environ

from sqlalchemy import URL, create_engine, event, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool


def database_url() -> str | URL | None:
    if value := environ.get("DATABASE_URL"):
        return value
    if host := environ.get("POSTGRES_HOST"):
        return URL.create(
            "postgresql+psycopg",
            username=environ.get("POSTGRES_USER", "ats"),
            password=environ["POSTGRES_PASSWORD"],
            host=host,
            database=environ.get("POSTGRES_DB", "ats"),
        )
    return None


def make_sessions(url: str | URL) -> sessionmaker[Session]:
    parsed = make_url(url)
    sqlite = parsed.get_backend_name() == "sqlite"
    if sqlite and parsed.database not in {None, "", ":memory:"}:
        engine = create_engine(parsed, poolclass=NullPool)
    else:
        engine = create_engine(parsed, pool_pre_ping=True)
    if sqlite:
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection: object, _: object) -> None:
            import sqlite3

            if isinstance(connection, sqlite3.Connection):
                connection.execute("PRAGMA foreign_keys=ON")
    return sessionmaker(engine, expire_on_commit=False)
