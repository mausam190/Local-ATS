"""Suppress future synchronization after a privacy deletion."""

import sqlalchemy as sa
from alembic import op

revision = "0007_suppressed"
down_revision = "0006_semantic"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("source_files", sa.Column("suppressed", sa.Boolean(), server_default=sa.false(),
                                            nullable=False))


def downgrade() -> None:
    op.drop_column("source_files", "suppressed")
