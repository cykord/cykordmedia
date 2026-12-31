"""Trusted local pipe from staging_login. No desktop database configuration."""

import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request
from uuid import UUID

import psycopg

from scripts.deploy_staging_auth import https_opener
from scripts.staging_identity import MIGRATOR, REVISION, Stop, endpoint, require
from scripts.staging_login import ISSUER, ROOT, validate

PROFILE = "https://cykord-staging-api-8xxux.ondigitalocean.app/api/v1/users/me"


def grant(db: psycopg.Connection, subject: str) -> UUID:
    """Only create a new, dedicated grant or verify an exact existing one."""
    UUID(subject)
    db.execute("""LOCK TABLE identity.users, identity.roles, identity.permissions,
               identity.role_permissions, identity.user_roles IN SHARE ROW EXCLUSIVE MODE""")
    rows = db.execute(
        """
        SELECT id, issuer, subject, active, display_name FROM identity.users
        WHERE (issuer=%s AND subject=%s) OR display_name='Studio Demo'
    """,
        (ISSUER, subject),
    ).fetchall()
    if rows:
        require(
            len(rows) == 1 and rows[0][1:] == (ISSUER, subject, True, "Studio Demo"),
            "Disabled or conflicting identity. No changes.",
        )
        uid = rows[0][0]
    else:
        require(
            db.execute("SELECT 1 FROM identity.roles WHERE code='staging_demo'").fetchone() is None,
            "Existing role conflicts with a new mapping.",
        )
        uid = db.execute(
            """INSERT INTO identity.users(issuer,subject,display_name,active)
            VALUES (%s,%s,'Studio Demo',true) RETURNING id""",
            (ISSUER, subject),
        ).fetchone()[0]
        rid = db.execute(
            "INSERT INTO identity.roles(code) VALUES ('staging_demo') RETURNING id"
        ).fetchone()[0]
        db.execute(
            "INSERT INTO identity.permissions(code)VALUES('users.read_self') ON CONFLICT DO NOTHING"
        )
        db.execute(
            """INSERT INTO identity.role_permissions(role_id,permission_id)
                   SELECT %s,id FROM identity.permissions WHERE code='users.read_self'""",
            (rid,),
        )
        db.execute("INSERT INTO identity.user_roles(user_id,role_id) VALUES (%s,%s)", (uid, rid))
        db.execute(
            """INSERT INTO system.audit_logs(action,target_type,target_id,request_id)
                   VALUES ('staging_demo.grant','user',%s,gen_random_uuid())""",
            (uid,),
        )
    grants = db.execute(
        """
        SELECT ur.user_id,r.code,p.code FROM identity.roles r
        LEFT JOIN identity.user_roles ur ON ur.role_id=r.id
        LEFT JOIN identity.role_permissions rp ON rp.role_id=r.id
        LEFT JOIN identity.permissions p ON p.id=rp.permission_id
        WHERE ur.user_id=%s OR r.code='staging_demo'
    """,
        (uid,),
    ).fetchall()
    require(grants == [(uid, "staging_demo", "users.read_self")], "Unexpected role or permissions.")
    return uid


def profile(token: str | None, status: int, uid: UUID | None = None) -> UUID:
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        response = https_opener().open(Request(PROFILE, headers=headers), timeout=12)
    except HTTPError as exc:
        response = exc
    with response:
        require(
            response.status == status and response.headers.get("Cache-Control") == "no-store",
            "Unexpected hosted response.",
        )
        rid = UUID(response.headers["X-Request-ID"])
        data = json.loads(response.read(8192))
        if status == 200:
            if uid is None:
                uid = UUID(data["id"])
            require(
                data == {"id": str(uid), "display_name": "Studio Demo"}, "Wrong hosted identity."
            )
        else:
            require(data["error"]["code"] == "http_401", "Unexpected denial.")
        print(f"Hosted profile HTTP {status}, request {rid}", flush=True)
        return rid


def main(access: str, identity: str, password: str) -> None:
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    subject = validate(access, identity)
    profile(None, 401)
    profile(identity, 401)
    host = (ROOT / ".local/staging/api-db-host").read_text().strip()
    opts = endpoint(host, "25060", Path.home() / "Downloads/ca-certificate.crt")
    with psycopg.connect(**opts, user=MIGRATOR, password=password, autocommit=True) as db:
        require(
            db.pgconn.ssl_in_use and db.info.server_version // 10000 == 17,
            "TLS or version mismatch.",
        )
        require(
            db.execute("SELECT current_database(),current_user,session_user").fetchone()
            == ("cykord_staging", MIGRATOR, MIGRATOR),
            "Unexpected staging login.",
        )
        require(
            db.execute("SELECT version_num FROM alembic.alembic_version").fetchall()
            == [(REVISION,)],
            "Unexpected schema revision.",
        )
        with db.transaction():
            uid = grant(db, subject)
        print("Committed or verified the read-self-only staging mapping.", flush=True)
        rid = profile(access, 200, uid)
        require(
            db.execute(
                """SELECT count(*) FROM system.audit_logs WHERE action='identity.read_self'
            AND actor_id=%s AND target_id=%s AND target_type='user' AND request_id=%s""",
                (uid, uid, rid),
            ).fetchone()
            == (1,),
            "Profile audit mismatch.",
        )
        print("Verified matching hosted profile and audit record.")


if __name__ == "__main__":
    try:
        main(*json.load(sys.stdin))
    except Stop as exc:
        sys.exit(str(exc))
    except Exception as exc:
        sys.exit(
            f"Staging profile check stopped ({type(exc).__name__}). Check last completed step."
        )
