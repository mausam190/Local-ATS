"""Separate industry classification from job title."""
import sqlalchemy as sa
from alembic import op

revision = "0009_industry"
down_revision = "0008_interview"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("candidates", sa.Column("industry", sa.String(120)))
    op.create_index("ix_candidates_industry", "candidates", ["industry"])


def downgrade() -> None:
    op.drop_index("ix_candidates_industry", table_name="candidates")
    op.drop_column("candidates", "industry")
