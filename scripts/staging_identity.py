"""Bootstrap only the reviewed Cykord staging identity revision from a trusted terminal."""

import os
import re
import ssl
import sys
import warnings
from contextlib import ExitStack
from getpass import GetPassWarning, getpass
from hashlib import sha256
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, create_engine
from sqlalchemy.pool import NullPool

MIGRATIONS = Path(__file__).resolve().parents[1] / "apps/web/migrations"
REVISION = "0001_identity"
PIN = "248a761fafb89f3026988797cb5accaaa7e0732f543e417b6ae30e78a6244296"
DATABASE = "cykord_staging"
ADMIN, MIGRATOR, APP = "doadmin", "cykord_migrator", "cykord_app"
HOST = re.compile(r"cykord-staging-pg(?:-[a-z0-9-]+)?(?:\.[a-z0-9-]+)*\.db\.ondigitalocean\.com")
GRANTS = """
REVOKE EXECUTE ON FUNCTION system.protect_audit() FROM PUBLIC;
GRANT USAGE ON SCHEMA identity, system TO cykord_app;
GRANT SELECT (id, display_name, issuer, subject, active) ON identity.users TO cykord_app;
GRANT SELECT (user_id, role_id) ON identity.user_roles TO cykord_app;
GRANT SELECT (permission_id, role_id) ON identity.role_permissions TO cykord_app;
GRANT SELECT (id, code) ON identity.permissions TO cykord_app;
GRANT SELECT (user_id, token_digest, revoked_at, expires_at),
 INSERT (user_id, token_digest, expires_at), UPDATE (revoked_at)
 ON identity.sessions TO cykord_app;
GRANT INSERT (actor_id, action, target_type, target_id, request_id)
 ON system.audit_logs TO cykord_app;
"""


class Stop(Exception):
    """Safe, credential-free operator message."""


def require(ok: object, reason: str) -> None:
    if not ok:
        raise Stop(reason)


def reviewed_revision() -> ScriptDirectory:
    files = list((MIGRATIONS / "versions").glob("*.py"))
    require(len(files) == 1 and files[0].name == REVISION + ".py", "Unexpected revision set")
    require(sha256(files[0].read_bytes()).hexdigest() == PIN, "Revision content changed")
    scripts = ScriptDirectory(str(MIGRATIONS))
    require(scripts.get_heads() == [REVISION], "Unexpected migration head")
    return scripts


def endpoint(host: str, port: str, ca: Path) -> dict[str, str]:
    require(HOST.fullmatch(host) and port == "25060", "Expected staging direct host and port 25060")
    require(ca.is_file(), "Missing cluster CA file")
    require(
        ssl.create_default_context(cafile=str(ca)).cert_store_stats()["x509_ca"],
        "Invalid CA certificate",
    )
    return dict(
        host=host,
        port=port,
        dbname=DATABASE,
        sslmode="verify-full",
        sslrootcert=str(ca.resolve()),
        gssencmode="disable",
        connect_timeout="10",
        options="-c search_path=pg_catalog -c statement_timeout=30000 "
        "-c lock_timeout=5000 -c idle_in_transaction_session_timeout=60000",
    )


def verify_login(conn: Connection, role: str) -> None:
    raw = conn.connection.driver_connection
    require(
        raw.pgconn.ssl_in_use and raw.info.server_version // 10000 == 17,
        "Expected TLS and PostgreSQL 17",
    )
    row = conn.exec_driver_sql("SELECT current_database(),current_user,session_user").one()
    require(tuple(row) == (DATABASE, role, role), "Unexpected database or login")
    conn.commit()


def no_create(admin: Connection) -> None:
    require(
        admin.exec_driver_sql("""
        SELECT NOT has_database_privilege('cykord_migrator',current_database(),'CREATE')
    """).scalar_one(),
        "Migrator still has database CREATE. Verify cleanup as administrator.",
    )


def preflight(admin: Connection, migrator: Connection) -> None:
    require(
        admin.exec_driver_sql("""
      SELECT pg_try_advisory_lock(7342517161201)
    """).scalar_one(),
        "Another bootstrap is active",
    )
    require(
        admin.exec_driver_sql(f"""
      SELECT has_database_privilege(current_database(),'CREATE WITH GRANT OPTION')
        AND NOT pg_is_in_recovery()
        AND NOT EXISTS (SELECT FROM pg_stat_activity WHERE usename='cykord_migrator'
            AND pid <> {int(migrator.connection.driver_connection.info.backend_pid)})
        AND (SELECT count(*) FROM pg_roles
            WHERE rolname IN ('cykord_app','cykord_migrator','keycloak_app')
            AND rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls
            OR rolreplication))=3
        AND NOT EXISTS (SELECT FROM pg_roles r CROSS JOIN pg_database d
          WHERE r.rolname IN ('cykord_app','cykord_migrator','keycloak_app')
          AND d.datname IN ('cykord_staging','keycloak_staging','defaultdb')
          AND has_database_privilege(r.oid,d.oid,'CONNECT') <>
            CASE WHEN r.rolname='keycloak_app' THEN d.datname='keycloak_staging'
                 ELSE d.datname='cykord_staging' END)
        AND (SELECT count(*) FROM pg_database WHERE datname IN
            ('cykord_staging','keycloak_staging','defaultdb'))=3
        AND NOT has_database_privilege('cykord_app',current_database(),'CREATE')
        AND NOT EXISTS (SELECT FROM pg_namespace WHERE
            nspname IN ('identity','system','alembic','keycloak') OR
            has_schema_privilege('cykord_app',oid,'CREATE') OR
            has_schema_privilege('cykord_migrator',oid,'CREATE'))
        AND NOT EXISTS (SELECT FROM pg_class WHERE relnamespace='public'::regnamespace
            AND relkind IN ('r','p','v','m','f'))
    """).scalar_one(),
        "Unexpected grants, sessions, objects or database state",
    )
    no_create(admin)


def upgrade(conn: Connection, scripts: ScriptDirectory) -> None:
    conn.exec_driver_sql("CREATE SCHEMA alembic")
    ctx = MigrationContext.configure(conn, opts={"version_table_schema": "alembic"})
    revision = scripts.get_revision(REVISION)
    require(revision and revision.down_revision is None, "Unexpected migration parent")
    with Operations.context(ctx):
        revision.module.upgrade()
    ctx.stamp(scripts, REVISION)
    for statement in GRANTS.strip().rstrip(";").split(";"):
        conn.exec_driver_sql(statement)
    verify_objects(conn)


def verify_objects(conn: Connection) -> None:
    require(
        conn.exec_driver_sql("SELECT version_num FROM alembic.alembic_version").scalar_one()
        == REVISION,
        "Unexpected version",
    )
    require(
        conn.exec_driver_sql("""
        SELECT (SELECT count(*) FROM pg_namespace WHERE nspname IN ('identity','system','alembic')
            AND nspowner='cykord_migrator'::regrole)=3
        AND (SELECT count(*) FROM pg_class WHERE relnamespace IN
            ('identity'::regnamespace,'system'::regnamespace,'alembic'::regnamespace)
            AND relkind='r' AND relowner='cykord_migrator'::regrole)=8
        AND EXISTS (SELECT FROM pg_trigger WHERE tgrelid='system.audit_logs'::regclass
            AND tgname='protect_audit' AND tgenabled='O')
        AND NOT has_schema_privilege('cykord_app','alembic','USAGE')
        AND NOT has_schema_privilege('cykord_app','identity','CREATE')
        AND NOT has_schema_privilege('cykord_app','system','CREATE')
        AND NOT has_any_column_privilege('cykord_app','identity.users','UPDATE')
        AND NOT has_any_column_privilege('cykord_app','system.audit_logs','SELECT,UPDATE')
        AND NOT has_table_privilege('cykord_app','system.audit_logs','DELETE,TRUNCATE')
        AND NOT has_column_privilege('cykord_app','identity.sessions','expires_at','UPDATE')
        AND has_column_privilege('cykord_app','identity.sessions','revoked_at','UPDATE')
        AND has_column_privilege('cykord_app','system.audit_logs','actor_id','INSERT')
    """).scalar_one(),
        "Object ownership, trigger or runtime grant mismatch",
    )


def bootstrap(admin: Connection, migrator: Connection, app: Connection) -> None:
    scripts = reviewed_revision()
    preflight(admin, migrator)
    print("Baseline verified. Applying only 0001_identity.")
    with migrator.begin():
        try:
            admin.exec_driver_sql("GRANT CREATE ON DATABASE cykord_staging TO cykord_migrator")
            upgrade(migrator, scripts)
        finally:
            print("Removing temporary database CREATE before migration commit.")
            admin.exec_driver_sql("REVOKE CREATE ON DATABASE cykord_staging FROM cykord_migrator")
            no_create(admin)
            print("Temporary CREATE removal verified.")
    print("Migration committed. Checking runtime access.")
    verify_objects(migrator)
    with app.begin():
        app.exec_driver_sql("SET TRANSACTION READ ONLY")
        app.exec_driver_sql("""
          SELECT u.id,u.display_name,u.active,u.issuer,u.subject,s.token_digest,s.expires_at,
                 s.revoked_at,p.code FROM identity.users u
          JOIN identity.sessions s ON s.user_id=u.id
          JOIN identity.user_roles ur ON ur.user_id=u.id
          JOIN identity.role_permissions rp ON rp.role_id=ur.role_id
          JOIN identity.permissions p ON p.id=rp.permission_id LIMIT 0
        """)
    print("Verified 0001_identity, ownership, audit trigger and runtime access.")


def main() -> None:
    require(sys.stdin.isatty(), "Use an interactive terminal")
    warnings.simplefilter("error", GetPassWarning)
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    host = input("Direct public host for cykord-staging-pg: ").strip().lower()
    port = input("Direct port [25060]: ").strip() or "25060"
    path = input("CA path [~/Downloads/ca-certificate.crt]: ").strip()
    settings = endpoint(host, port, Path(path or "~/Downloads/ca-certificate.crt").expanduser())
    reviewed_revision()
    require(
        input("Recovery point available and writers paused? [yes/no] ").strip() == "yes",
        "Check recovery readiness and pause writers first",
    )
    with ExitStack() as stack:
        connections = []
        for role in (ADMIN, MIGRATOR, APP):
            password = getpass(f"{role} password (hidden): ")
            require(password, "Missing password")
            engine = create_engine(
                "postgresql+psycopg://",
                poolclass=NullPool,
                connect_args=dict(settings, user=role, password=password),
                hide_parameters=True,
            )
            conn = stack.enter_context(engine.connect())
            verify_login(conn, role)
            connections.append(conn)
        connections[0].execution_options(isolation_level="AUTOCOMMIT")
        bootstrap(*connections)


if __name__ == "__main__":
    try:
        main()
    except Stop as exc:
        sys.exit(f"Stopped: {exc}")
    except (Exception, KeyboardInterrupt) as exc:
        state = getattr(getattr(exc, "orig", exc), "sqlstate", None)
        sys.exit(
            f"Stopped ({type(exc).__name__}, SQLSTATE {state or 'unavailable'}). "
            "Check temporary CREATE and revision status before retrying."
        )
