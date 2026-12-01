"""Semantic vectors and admin external-model opt-in."""

import sqlalchemy as sa
from alembic import op

revision = "0006_semantic"
down_revision = "0005_full_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "privacy_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("allow_external_resume_ai", sa.Boolean(), nullable=False),
    )
    if op.get_context().dialect.name == "postgresql":
        op.execute(
            "CREATE TABLE candidate_embeddings ("
            "source_file_id uuid REFERENCES source_files(id) ON DELETE CASCADE, "
            "chunk integer, candidate_id uuid NOT NULL REFERENCES candidates(id) ON DELETE CASCADE, "
            "model varchar(64) NOT NULL, embedding vector NOT NULL, PRIMARY KEY (source_file_id, chunk))"
        )
        op.execute("CREATE INDEX ix_candidate_embeddings_model ON candidate_embeddings (model)")
        op.execute("CREATE INDEX ix_candidate_embeddings_768 ON candidate_embeddings USING hnsw "
                   "((embedding::vector(768)) vector_cosine_ops) WHERE vector_dims(embedding) = 768")


def downgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP TABLE candidate_embeddings")
    op.drop_table("privacy_settings")
