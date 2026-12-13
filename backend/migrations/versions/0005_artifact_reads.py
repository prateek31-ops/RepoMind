"""Hoist the invariant membership check out of graph joins."""

from alembic import op

revision = "0005_artifact_reads"
down_revision = "0004_syntax"


def policy(role: str) -> None:
    for table in (
        "analyses",
        "syntax_units",
        "symbols",
        "syntax_chunks",
        "graph_nodes",
        "dependency_edges",
    ):
        op.execute(f"""ALTER POLICY artifact_read ON {table} USING (
          repo_id=NULLIF(current_setting('rm.repo',true),'')::uuid AND {role} IS NOT NULL
        )""")


def upgrade() -> None:
    # The equality guard makes the uncorrelated argument identical for every visible row.
    policy("(SELECT rm_role(NULLIF(current_setting('rm.repo',true),'')::uuid))")


def downgrade() -> None:
    policy("rm_role(repo_id)")
