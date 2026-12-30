"""Studio identities, access grants, sessions and audit events."""

from alembic import op

revision = "0001_identity"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA identity")
    op.execute("CREATE SCHEMA system")
    op.execute("""
        CREATE TABLE identity.users (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            issuer text NOT NULL CHECK (issuer <> ''),
            subject text NOT NULL CHECK (subject <> ''),
            display_name text NOT NULL,
            active boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (issuer, subject)
        )
    """)
    for table in ("roles", "permissions"):
        op.execute(f"""
            CREATE TABLE identity.{table} (
                id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
                code text UNIQUE NOT NULL CHECK (code <> ''),
                created_at timestamptz NOT NULL DEFAULT now()
            )
        """)
    op.execute("""
        CREATE TABLE identity.user_roles (
            user_id uuid REFERENCES identity.users(id),
            role_id uuid REFERENCES identity.roles(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, role_id)
        )
    """)
    op.execute("CREATE INDEX user_roles_role ON identity.user_roles(role_id)")
    op.execute("""
        CREATE TABLE identity.role_permissions (
            role_id uuid REFERENCES identity.roles(id),
            permission_id uuid REFERENCES identity.permissions(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (role_id, permission_id)
        )
    """)
    op.execute("CREATE INDEX grants_perm ON identity.role_permissions(permission_id)")
    op.execute("""
        CREATE TABLE identity.sessions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES identity.users(id),
            token_digest bytea UNIQUE NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL CHECK (expires_at > created_at),
            revoked_at timestamptz
        )
    """)
    op.execute("CREATE INDEX sessions_user ON identity.sessions(user_id, expires_at)")
    op.execute("""
        CREATE TABLE system.audit_logs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            actor_id uuid REFERENCES identity.users(id),
            action text NOT NULL,
            target_type text NOT NULL,
            target_id uuid,
            request_id uuid NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX audit_actor ON system.audit_logs(actor_id, occurred_at)")
    op.execute(
        "CREATE INDEX audit_target ON system.audit_logs(target_type, target_id, occurred_at)"
    )
    op.execute("""
        CREATE FUNCTION system.protect_audit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Audit history is append-only';
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER protect_audit BEFORE UPDATE OR DELETE OR TRUNCATE
        ON system.audit_logs FOR EACH STATEMENT EXECUTE FUNCTION system.protect_audit()
    """)


def downgrade() -> None:
    if op.get_bind().engine.url.database != "cykord_test":
        raise RuntimeError("Rollback permitted only on the disposable test database")
    op.execute("DROP TABLE system.audit_logs")
    op.execute("DROP FUNCTION system.protect_audit()")
    for table in ("sessions", "role_permissions", "user_roles", "permissions", "roles", "users"):
        op.execute(f"DROP TABLE identity.{table}")
    op.execute("DROP SCHEMA identity")
    op.execute("DROP SCHEMA system")
