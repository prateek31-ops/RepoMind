"""Attempt-local counters survive a rejected embedding batch."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007_embedding_attempts"
down_revision = "0006_search"


def upgrade() -> None:
    op.add_column("job_attempts", sa.Column("embedding_stats", JSONB(), nullable=True))
    op.execute("GRANT UPDATE(embedding_stats) ON job_attempts TO repomind_app")


def downgrade() -> None:
    op.drop_column("job_attempts", "embedding_stats")
