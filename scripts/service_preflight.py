"""Read-only checks before the single approved managed service recovery exercise."""

import os
import re
import sys
import warnings
from datetime import UTC, datetime
from getpass import GetPassWarning, getpass
from pathlib import Path
from uuid import UUID

from sqlalchemy.engine import Connection

from scripts import staging_recovery as dr
from scripts.staging_identity import Stop, require

SOURCE = "cykord-staging-pg"
COPY = "cykord-staging-pg-drill-1231b"
RUN = dr.HOME / "service-1231b"


def check_host(host: str, *, restored: bool) -> None:
    prefix = COPY if restored else SOURCE
    require(
        re.fullmatch(
            re.escape(prefix) + r"-do-user-[0-9]+-[0-9]+\.[a-z0-9]+\.db\.ondigitalocean\.com", host
        ),
        "Unexpected cluster hostname.",
    )


def check_run(path: Path) -> None:
    require(
        path.is_dir() and not path.is_symlink() and path.stat().st_mode & 0o077 == 0,
        "Expected a private run directory.",
    )
    require(
        all(p.name == "preflight.command" for p in path.iterdir()),
        "Existing run data. Inspect before retrying.",
    )


def check_source(db: Connection) -> str:
    dr.verify_objects(db)
    dr.check_identity(db)
    dr.check_runtime(db)
    rows = db.exec_driver_sql("SELECT subject FROM identity.users").scalars().all()
    require(len(rows) == 1, "Unexpected identity inventory.")
    clock = db.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    require(abs((datetime.now(UTC) - clock).total_seconds()) < 5, "Check workstation clock.")
    return str(UUID(rows[0]))


def check_realm(db: Connection, subject: str) -> None:
    dr.check_keycloak(db)
    rows = db.exec_driver_sql("""
        SELECT r.name,u.username,u.id FROM keycloak.user_entity u
        JOIN keycloak.realm r ON r.id=u.realm_id
    """).all()
    require(
        len(rows) == 3
        and {(r, u) for r, u, _ in rows}
        == {
            ("master", "cykord-bootstrap"),
            ("cykord-staging", "staging-operator"),
            ("cykord-staging", "studio-demo"),
        }
        and ("cykord-staging", "studio-demo", subject) in rows,
        "Unexpected Keycloak inventory or subject.",
    )
    require(
        db.exec_driver_sql("""
        SELECT NOT EXISTS (SELECT FROM keycloak.identity_provider)
        AND NOT EXISTS (SELECT FROM keycloak.realm_smtp_config)
        AND NOT EXISTS (SELECT FROM keycloak.realm_attribute
                        WHERE name='frontendUrl' AND coalesce(value,'') <> '')
        AND NOT EXISTS (SELECT FROM keycloak.realm_events_listeners
                        WHERE value <> 'jboss-logging')
    """).scalar_one(),
        "Review external integrations or issuer overrides before proceeding.",
    )


def main() -> None:
    require(sys.stdin.isatty(), "Interactive terminal required.")
    warnings.simplefilter("error", GetPassWarning)
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    check_run(RUN)
    host = (dr.HOME / "api-db-host").read_text().strip()
    check_host(host, restored=False)
    print("Read-only source checks. No markers or restore will be created.")
    for role in (dr.MIGRATOR, "keycloak_app"):
        password = getpass(f"Source {role} database password (hidden): ")
        require(password, "Cancelled.")
        with dr.connection(host, dr.CA, role, password, True) as db:
            if role == dr.MIGRATOR:
                subject = check_source(db)
                print("Verified schema, mapping, permissions, clock and CONNECT boundaries.")
            else:
                check_realm(db, subject)
        del password
    print("Source preflight passed. Verified subject, MFA, bootstrap and integration checks.")


if __name__ == "__main__":
    try:
        main()
    except Stop as exc:
        sys.exit(str(exc))
    except Exception as exc:
        code = getattr(getattr(exc, "orig", None), "sqlstate", None)
        sys.exit(f"Read-only preflight stopped ({type(exc).__name__}, SQLSTATE {code}).")
