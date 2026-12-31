"""Mark the staging source once, then verify only a distinct PITR copy."""

import json
import os
import re
import sys
import time
import warnings
from datetime import UTC, datetime
from getpass import GetPassWarning, getpass
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection
from sqlalchemy.pool import NullPool

from scripts.staging_identity import MIGRATOR, Stop, endpoint, require, verify_objects
from scripts.staging_login import ISSUER, ROOT

HOME = ROOT / ".local/staging"
STATE = HOME / "pitr-markers.json"
COPY = "cykord-staging-pg-drill-1230"
CA = Path.home() / "Downloads/ca-certificate.crt"


def target(host: str, source: str) -> None:
    require(
        host != source
        and re.fullmatch(
            re.escape(COPY) + r"(?:-[a-z0-9-]+)?(?:\.[a-z0-9-]+)*\.db\.ondigitalocean\.com", host
        ),
        "Expected only the temporary restore hostname.",
    )


def connection(host: str, ca: Path, user: str, password: str, readonly: bool) -> Connection:
    options = endpoint(host, "25060", ca)
    if user == "keycloak_app":
        options["dbname"] = "keycloak_staging"
    if readonly:
        options["options"] += " -c default_transaction_read_only=on"
    conn = create_engine(
        "postgresql+psycopg://",
        poolclass=NullPool,
        hide_parameters=True,
        connect_args=dict(options, user=user, password=password),
    ).connect()
    raw = conn.connection.driver_connection
    require(
        raw.pgconn.ssl_in_use and raw.info.server_version // 10000 == 17, "TLS or version mismatch."
    )
    row = conn.exec_driver_sql(
        "SELECT current_database(),current_user,session_user,"
        "current_setting('transaction_read_only')"
    ).one()
    require(
        tuple(row) == (options["dbname"], user, user, "on" if readonly else "off"),
        "Unexpected session.",
    )
    return conn


def check_identity(c: Connection) -> None:
    require(
        c.execute(
            text("""
        SELECT count(*) FROM identity.users u
        JOIN identity.user_roles ur ON ur.user_id=u.id
        JOIN identity.roles r ON r.id=ur.role_id
        JOIN identity.role_permissions rp ON rp.role_id=r.id
        JOIN identity.permissions p ON p.id=rp.permission_id
        WHERE u.active AND u.issuer=:issuer AND u.display_name='Studio Demo'
          AND r.code='staging_demo' AND p.code='users.read_self'
    """),
            {"issuer": ISSUER},
        ).scalar_one()
        == 1,
        "Demo mapping mismatch.",
    )
    require(
        c.exec_driver_sql("""
        SELECT count(*)=9 AND bool_and(has_database_privilege(r.oid,d.oid,'CONNECT') =
        CASE WHEN r.rolname='keycloak_app' THEN d.datname='keycloak_staging'
             ELSE d.datname='cykord_staging' END)
        FROM pg_roles r CROSS JOIN pg_database d
        WHERE r.rolname IN ('cykord_migrator','cykord_app','keycloak_app')
        AND d.datname IN ('cykord_staging','keycloak_staging','defaultdb')
    """).scalar_one(),
        "CONNECT boundaries differ.",
    )


def markers(c: Connection, rid: UUID) -> list[str]:
    return list(
        c.execute(
            text("""
        SELECT action FROM system.audit_logs WHERE request_id=:rid ORDER BY occurred_at
    """),
            {"rid": rid},
        ).scalars()
    )


def stamp(c: Connection, rid: UUID, label: str) -> None:
    c.execute(
        text("""INSERT INTO system.audit_logs(action,target_type,request_id)
                   VALUES (:action,'recovery_drill',:rid)"""),
        {"rid": rid, "action": label},
    )
    c.commit()


def mark(c: Connection) -> None:
    verify_objects(c)
    check_identity(c)
    rid = uuid4()
    with STATE.open("x") as f:
        stamp(c, rid, "recovery.before")
        time.sleep(3)
        point = (
            c.exec_driver_sql("SELECT clock_timestamp()")
            .scalar_one()
            .astimezone(UTC)
            .replace(microsecond=0)
        )
        time.sleep(3)
        stamp(c, rid, "recovery.after")
        require(markers(c, rid) == ["recovery.before", "recovery.after"], "Check source markers.")
        end = c.exec_driver_sql("SELECT clock_timestamp()").scalar_one().astimezone(UTC)
        json.dump({"id": str(rid), "point": point.isoformat(), "end": end.isoformat()}, f)
    print(
        "Source markers committed. Restore",
        COPY,
        "at",
        point.astimezone(ZoneInfo("America/New_York")).isoformat(),
    )


def check_runtime(c: Connection) -> None:
    permissions = (
        c.execute(
            text("""
        SELECT p.code FROM identity.users u
        JOIN identity.user_roles ur ON ur.user_id=u.id
        JOIN identity.role_permissions rp ON rp.role_id=ur.role_id
        JOIN identity.permissions p ON p.id=rp.permission_id
        WHERE u.active AND u.issuer=:issuer AND u.display_name='Studio Demo'
    """),
            {"issuer": ISSUER},
        )
        .scalars()
        .all()
    )
    require(permissions == ["users.read_self"], "Unexpected runtime permissions.")


def check_keycloak(db: Connection) -> None:
    require(
        db.exec_driver_sql("""
        SELECT count(*)=2 AND bool_and(u.enabled) AND
        bool_or(u.username='staging-operator' AND EXISTS
          (SELECT FROM keycloak.credential c WHERE c.user_id=u.id AND c.type='otp'))
        FROM keycloak.user_entity u JOIN keycloak.realm r ON r.id=u.realm_id
        WHERE r.name='cykord-staging' AND u.username IN ('studio-demo','staging-operator')
    """).scalar_one(),
        "Keycloak users or OTP mismatch.",
    )
    require(
        db.exec_driver_sql("""
        SELECT count(*)=1 AND NOT bool_or(u.enabled) FROM keycloak.user_entity u
        JOIN keycloak.realm r ON r.id=u.realm_id
        WHERE r.name='master' AND u.username='cykord-bootstrap'
    """).scalar_one(),
        "Bootstrap state mismatch.",
    )


def verify(host: str, ca: Path, passwords: dict[str, str]) -> None:
    state = json.loads(STATE.read_text())
    rid = UUID(state["id"])
    print("Checking copy schema, markers and database isolation.")
    with connection(host, ca, MIGRATOR, passwords[MIGRATOR], True) as db:
        verify_objects(db)
        check_identity(db)
        require(markers(db, rid) == ["recovery.before"], "Restore point mismatch.")
        before = db.execute(
            text("SELECT occurred_at FROM system.audit_logs WHERE request_id=:rid"), {"rid": rid}
        ).scalar_one()
        require(before <= datetime.fromisoformat(state["point"]), "Unexpected marker time.")
    print("Checking API permissions.")
    with connection(host, ca, "cykord_app", passwords["cykord_app"], True) as db:
        check_runtime(db)
    print("Checking Keycloak state.")
    with connection(host, ca, "keycloak_app", passwords["keycloak_app"], True) as db:
        check_keycloak(db)
    gap = (datetime.fromisoformat(state["end"]) - before).total_seconds()
    require(0 <= gap <= 900, "Marker gap outside target.")
    verified = datetime.now(UTC).isoformat()
    (HOME / "pitr-verified.json").write_text(
        json.dumps(
            {
                "id": str(rid),
                "copy": COPY,
                "verified": verified,
                "gap_seconds": gap,
            }
        )
    )
    print("Verified markers, schema, grants, isolation, Keycloak OTP and disabled bootstrap.")
    print(f"Synthetic marker gap {gap:.1f} seconds. Verified UTC {verified}")


def main() -> None:
    require(sys.stdin.isatty(), "Interactive terminal required.")
    warnings.simplefilter("error", GetPassWarning)
    os.umask(0o077)
    for name in list(os.environ):
        if name.startswith("PG"):
            del os.environ[name]
    source = (HOME / "api-db-host").read_text().strip()
    if sys.argv[1:] == ["mark"]:
        require(not STATE.exists(), "Marker file exists. Inspect previous attempt.")
        with connection(
            source, CA, MIGRATOR, getpass("Source cykord_migrator password (hidden): "), False
        ) as db:
            mark(db)
    elif len(sys.argv) in (2, 4) and sys.argv[1] == "verify":
        host = (
            sys.argv[2]
            if len(sys.argv) == 4
            else input("Restore copy public hostname only: ").strip()
        )
        target(host, source)
        ca = Path(
            sys.argv[3] if len(sys.argv) == 4 else input("Restore copy CA file path: ").strip()
        ).expanduser()
        verify(
            host,
            ca,
            {
                u: getpass(f"Copy {u} password (hidden): ")
                for u in (MIGRATOR, "cykord_app", "keycloak_app")
            },
        )
    else:
        raise Stop("Choose mark or verify.")


if __name__ == "__main__":
    try:
        main()
    except Stop as exc:
        sys.exit(str(exc))
    except Exception as exc:
        code = getattr(getattr(exc, "orig", exc), "sqlstate", None)
        sys.exit(f"Stopped ({type(exc).__name__}, SQLSTATE {code}). Check state before retrying.")
