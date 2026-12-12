"""Session, membership, scoped credential and audit isolation."""

import sqlalchemy as sa
from alembic import op

revision = "0002_identity"
down_revision = "0001_worker_probes"


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("normalized_email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_email"),
    )
    op.create_table(
        "repositories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("source_kind", sa.String(length=8), nullable=False),
        sa.Column("source_locator", sa.String(length=160), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("default_ref", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source_kind IN ('github','local')", name="source_kind_allowed"
        ),
        sa.CheckConstraint("length(trim(display_name)) > 0", name="repository_name"),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_repository_order", "repositories", ["created_at", "id"], unique=False
    )
    op.create_index(
        "uq_active_source",
        "repositories",
        ["created_by", "source_kind", "source_locator"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("expires_at > created_at", name="session_lifetime"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index(
        op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], unique=False
    )
    op.create_index(op.f("ix_sessions_user_id"), "sessions", ["user_id"], unique=False)
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("repo_id", sa.Uuid(), nullable=True),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=8), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("decision IN ('allow','deny')", name="audit_decision"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["repo_id"],
            ["repositories.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_actor_events", "audit_events", ["actor_id", "occurred_at"], unique=False
    )
    op.create_index(
        op.f("ix_audit_events_request_id"), "audit_events", ["request_id"], unique=False
    )
    op.create_index(
        "ix_repo_events", "audit_events", ["repo_id", "occurred_at"], unique=False
    )
    op.create_table(
        "credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("repo_id", sa.Uuid(), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("scope = 'metadata:read'", name="credential_scope"),
        sa.CheckConstraint("expires_at > created_at", name="credential_lifetime"),
        sa.ForeignKeyConstraint(
            ["repo_id"],
            ["repositories.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index(
        op.f("ix_credentials_repo_id"), "credentials", ["repo_id"], unique=False
    )
    op.create_table(
        "members",
        sa.Column("repo_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=12), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('owner','maintainer','viewer')", name="member_role"
        ),
        sa.ForeignKeyConstraint(
            ["repo_id"],
            ["repositories.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("repo_id", "user_id"),
    )
    op.create_index(
        "ix_user_repositories", "members", ["user_id", "repo_id"], unique=False
    )
    # The migration owner may bypass RLS inside these fixed-search-path helpers.
    # Policy lookups are always for the transaction's current principal.
    op.execute("""
        CREATE FUNCTION rm_actor() RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT NULLIF(current_setting('rm.actor', true), '')::uuid
        $$;
        CREATE FUNCTION rm_role(target uuid) RETURNS text LANGUAGE sql STABLE
            SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
            SELECT m.role FROM members m JOIN repositories r ON r.id=m.repo_id
              WHERE m.repo_id=target AND m.user_id=rm_actor() AND r.deleted_at IS NULL
        $$;
        CREATE FUNCTION rm_first_owner() RETURNS trigger LANGUAGE plpgsql
            SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            INSERT INTO members(repo_id,user_id,role) VALUES (NEW.id,NEW.created_by,'owner');
            RETURN NEW;
        END $$;
        CREATE TRIGGER first_owner AFTER INSERT ON repositories
          FOR EACH ROW EXECUTE FUNCTION rm_first_owner();
        CREATE FUNCTION rm_keep_owner() RETURNS trigger LANGUAGE plpgsql
            SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
        BEGIN
            IF OLD.role='owner' AND (TG_OP='DELETE' OR NEW.role <> 'owner') THEN
                PERFORM 1 FROM repositories WHERE id=OLD.repo_id FOR UPDATE;
                IF NOT EXISTS (SELECT FROM members WHERE repo_id=OLD.repo_id
                    AND role='owner' AND user_id<>OLD.user_id) THEN
                    RAISE EXCEPTION 'Last owner' USING ERRCODE='23514';
                END IF;
            END IF;
            IF TG_OP='DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER keep_owner BEFORE UPDATE OR DELETE ON members
          FOR EACH ROW EXECUTE FUNCTION rm_keep_owner();
        REVOKE ALL ON FUNCTION rm_role(uuid), rm_actor(), rm_first_owner(), rm_keep_owner() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION rm_role(uuid), rm_actor() TO repomind_app;

        ALTER TABLE users ENABLE ROW LEVEL SECURITY;
        ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE repositories ENABLE ROW LEVEL SECURITY;
        ALTER TABLE members ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
        ALTER TABLE credentials ENABLE ROW LEVEL SECURITY;
        CREATE POLICY user_lookup ON users FOR SELECT USING
          (id=rm_actor() OR normalized_email=current_setting('rm.login',true));
        CREATE POLICY register_user ON users FOR INSERT WITH CHECK
          (normalized_email=current_setting('rm.login',true));
        CREATE POLICY own_session ON sessions FOR SELECT USING
          (token_digest=current_setting('rm.session',true));
        CREATE POLICY new_session ON sessions FOR INSERT WITH CHECK (user_id=rm_actor());
        CREATE POLICY revoke_session ON sessions FOR UPDATE USING
          (token_digest=current_setting('rm.session',true) AND revoked_at IS NULL)
          WITH CHECK (revoked_at IS NOT NULL);

        CREATE POLICY see_repo ON repositories FOR SELECT USING (rm_role(id) IS NOT NULL);
        CREATE POLICY create_repo ON repositories FOR INSERT WITH CHECK
          (created_by=rm_actor() AND deleted_at IS NULL);
        CREATE POLICY edit_repo ON repositories FOR UPDATE
          USING (rm_role(id) IN ('owner','maintainer'))
          WITH CHECK (deleted_at IS NULL OR rm_role(id)='owner');
        CREATE POLICY see_member ON members FOR SELECT USING
          (user_id=rm_actor() OR rm_role(repo_id)='owner');
        CREATE POLICY manage_member ON members FOR ALL
          USING (rm_role(repo_id)='owner') WITH CHECK (rm_role(repo_id)='owner');
        CREATE POLICY read_credential ON credentials FOR SELECT USING
          (token_digest=current_setting('rm.credential',true) OR rm_role(repo_id)='owner');
        CREATE POLICY add_credential ON credentials FOR INSERT WITH CHECK
          (user_id=rm_actor() AND rm_role(repo_id)='owner');
        CREATE POLICY revoke_credential ON credentials FOR UPDATE
          USING (rm_role(repo_id)='owner') WITH CHECK (revoked_at IS NOT NULL);
        CREATE POLICY record_event ON audit_events FOR INSERT WITH CHECK
          (actor_id IS NOT DISTINCT FROM rm_actor());
        CREATE POLICY own_events ON audit_events FOR SELECT USING (actor_id=rm_actor());

        GRANT SELECT, INSERT ON users, audit_events TO repomind_app;
        GRANT SELECT, INSERT, UPDATE(revoked_at) ON sessions, credentials TO repomind_app;
        GRANT SELECT, INSERT, UPDATE(display_name,default_ref,deleted_at) ON repositories TO repomind_app;
        GRANT SELECT, INSERT, UPDATE(role,granted_at), DELETE ON members TO repomind_app;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER first_owner ON repositories;
        DROP TRIGGER keep_owner ON members;
        DROP FUNCTION rm_first_owner(), rm_keep_owner();
        DROP FUNCTION rm_role(uuid) CASCADE;
        DROP FUNCTION rm_actor() CASCADE;
    """)
    op.drop_index("ix_user_repositories", table_name="members")
    op.drop_table("members")
    op.drop_index(op.f("ix_credentials_repo_id"), table_name="credentials")
    op.drop_table("credentials")
    op.drop_index("ix_repo_events", table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_request_id"), table_name="audit_events")
    op.drop_index("ix_actor_events", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index(op.f("ix_sessions_user_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_expires_at"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_index(
        "uq_active_source",
        table_name="repositories",
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index("ix_repository_order", table_name="repositories")
    op.drop_table("repositories")
    op.drop_table("users")
