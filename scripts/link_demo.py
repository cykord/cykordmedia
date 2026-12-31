"""Grant the synthetic development account read-self access only."""

import os
import sys
from uuid import UUID

from keycloak_setup import HOME, ISSUER, ROOT
from sqlalchemy import create_engine, text

sys.path.insert(0, str(ROOT / "apps/web"))
from app.config import database_url  # noqa: E402


def main() -> None:
    if os.getenv("APP_ENV") != "development":
        raise SystemExit("Only the local development database is supported")
    values = dict(line.split("=", 1) for line in (HOME / "demo.env").read_text().splitlines())
    subject = str(UUID(values["DEMO_SUBJECT"]))
    with create_engine(database_url(os.environ), hide_parameters=True).begin() as db:
        params = {"issuer": ISSUER, "subject": subject}
        db.execute(
            text("""
            INSERT INTO identity.users(issuer,subject,display_name,active)
            VALUES (:issuer,:subject,'Studio Demo',true) ON CONFLICT DO NOTHING
        """),
            params,
        )
        uid = db.scalar(
            text(
                "SELECT id FROM identity.users WHERE issuer=:issuer AND subject=:subject AND active"
            ),
            params,
        )
        if uid is None:
            raise SystemExit("Account is disabled")
        db.execute(
            text("INSERT INTO identity.roles(code) VALUES ('local_demo') ON CONFLICT DO NOTHING")
        )
        db.execute(
            text(
                "INSERT INTO identity.permissions(code) VALUES ('users.read_self') "
                "ON CONFLICT DO NOTHING"
            )
        )
        db.execute(
            text("""
            INSERT INTO identity.role_permissions(role_id,permission_id)
            SELECT r.id,p.id FROM identity.roles r,identity.permissions p
            WHERE r.code='local_demo' AND p.code='users.read_self' ON CONFLICT DO NOTHING
        """)
        )
        assigned = db.scalar(
            text("""
            INSERT INTO identity.user_roles(user_id,role_id)
            SELECT :uid,id FROM identity.roles WHERE code='local_demo'
            ON CONFLICT DO NOTHING RETURNING role_id
        """),
            {"uid": uid},
        )
        if assigned:
            db.execute(
                text("""
                INSERT INTO system.audit_logs(action,target_type,target_id,request_id)
                VALUES ('local_demo.grant','user',:uid,gen_random_uuid())
            """),
                {"uid": uid},
            )
    print("Local profile linked.")


if __name__ == "__main__":
    main()
