"""Record end-to-end worker checks independently of future repository jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0001_worker_probes"
down_revision = None


def upgrade() -> None:
    # Vector is provisioned by the privileged bootstrap, never by the web role.
    op.execute("SELECT '[1,0]'::vector <=> '[0,1]'::vector")
    op.create_table(
        "worker_probes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column(
            "queued_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "state IN ('queued','running','succeeded','failed')", name="probe_state"
        ),
        sa.CheckConstraint(
            "(state IN ('succeeded','failed')) = (finished_at IS NOT NULL)",
            name="probe_terminal",
        ),
        sa.CheckConstraint("finished_at >= queued_at", name="probe_time_order"),
    )
    op.create_index("ix_worker_probes_queued_at", "worker_probes", ["queued_at"])
    op.execute("GRANT SELECT ON alembic_version TO repomind_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (state, finished_at) ON worker_probes TO repomind_app"
    )


def downgrade() -> None:
    op.drop_table("worker_probes")
    op.execute("REVOKE SELECT ON alembic_version FROM repomind_app")
