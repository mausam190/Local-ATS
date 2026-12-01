from alembic import context
from sqlalchemy import create_engine

from app import (
    imports,  # noqa: F401 - register import source tables
    privacy,  # noqa: F401 - register privacy settings
    queue,  # noqa: F401 - register queue tables
    recruitment,  # noqa: F401 - register recruitment tables
    resume_ai,  # noqa: F401 - register model cache tables
)
from app.accounts import Account
from app.settings import database_url

url = database_url()
if url is None:
    raise RuntimeError("Configure the database first")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Account.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Account.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
