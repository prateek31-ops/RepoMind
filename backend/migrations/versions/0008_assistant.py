"""Private assistant turns share the existing durable command and attempt ledger."""

from alembic import op

revision = "0008_assistant"
down_revision = "0007_embedding_attempts"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE index_jobs ADD COLUMN assistant boolean NOT NULL DEFAULT false;
    CREATE TABLE conversations (
        id uuid PRIMARY KEY, actor_id uuid NOT NULL REFERENCES users(id),
        repo_id uuid NOT NULL, snapshot_id uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY(repo_id,snapshot_id) REFERENCES snapshots(repo_id,id),
        UNIQUE(repo_id,snapshot_id,actor_id,id)
    );
    CREATE TABLE assistant_turns (
        id uuid PRIMARY KEY, actor_id uuid NOT NULL, repo_id uuid NOT NULL,
        snapshot_id uuid NOT NULL, index_id uuid NOT NULL, conversation_id uuid NOT NULL,
        question text NOT NULL, objective text NOT NULL, settings jsonb NOT NULL,
        checkpoint jsonb NOT NULL, result jsonb,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY(repo_id,snapshot_id,actor_id,conversation_id)
            REFERENCES conversations(repo_id,snapshot_id,actor_id,id),
        FOREIGN KEY(repo_id,snapshot_id,id) REFERENCES index_jobs(repo_id,target_id,id),
        FOREIGN KEY(repo_id,snapshot_id,index_id) REFERENCES search_indexes(repo_id,snapshot_id,id)
    );
    """)
    private = """actor_id=rm_actor() AND repo_id=NULLIF(current_setting('rm.repo',true),'')::uuid
                 AND rm_role(repo_id) IN ('owner','maintainer')"""
    for table in ("conversations", "assistant_turns"):
        admission = private
        if table == "assistant_turns":
            admission += """ AND result IS NULL AND EXISTS (
                SELECT FROM index_jobs j WHERE j.id=assistant_turns.id
                AND j.actor_id=rm_actor() AND j.assistant AND j.state='queued')"""
        op.execute(f"""
        ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
        GRANT SELECT,INSERT ON {table} TO repomind_app;
        CREATE POLICY private_read ON {table} FOR SELECT USING ({private});
        CREATE POLICY private_create ON {table} FOR INSERT WITH CHECK ({admission});
        """)
    lease = (
        private
        + """ AND id=NULLIF(current_setting('rm.job',true),'')::uuid
        AND EXISTS (SELECT FROM index_jobs j WHERE j.id=assistant_turns.id
        AND j.actor_id=rm_actor() AND j.assistant AND j.finished_at IS NULL
        AND j.lease_until>clock_timestamp()
        AND j.attempt=NULLIF(current_setting('rm.epoch',true),'')::integer)"""
    )
    op.execute(f"""
        GRANT UPDATE(checkpoint,result) ON assistant_turns TO repomind_app;
        CREATE POLICY leased ON assistant_turns FOR UPDATE USING ({lease} AND result IS NULL)
        WITH CHECK ({lease});
    """)


def downgrade() -> None:
    op.execute(
        "DROP TABLE assistant_turns, conversations; ALTER TABLE index_jobs DROP COLUMN assistant"
    )
