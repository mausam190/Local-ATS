"""Record scheduled interviews on the application."""

import sqlalchemy as sa
from alembic import op

revision = "0008_interview"
down_revision = "0007_suppressed"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("applications", sa.Column("interview_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("applications", "interview_at")
