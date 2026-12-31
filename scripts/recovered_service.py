"""Copy-only operations inside the network-disabled service container."""

import json
import os
import sys
from uuid import UUID

from sqlalchemy import create_engine, text

from scripts import recovery_fixture as fixture
from scripts import service_preflight as gate
from scripts import staging_recovery as dr
from scripts.keycloak_trial import check


def isolate(subject: str, password: str, session: str) -> None:
    req, admin, _ = fixture.provider(True, password)
    metadata = json.loads(req("GET", fixture.BASE + "/.well-known/openid-configuration")[1])
    check(
        metadata["issuer"] == fixture.COPY
        and "S256" in metadata["code_challenge_methods_supported"],
        "issuer",
    )
    for name, suffix in (
        ("authorization_endpoint", "auth"),
        ("token_endpoint", "token"),
        ("jwks_uri", "certs"),
    ):
        check(metadata[name] == fixture.COPY + "/protocol/openid-connect/" + suffix, "endpoint")
    root = fixture.ROOT
    user = root + "/users/" + str(UUID(subject))
    check(admin("GET", user)["username"] == "studio-demo", "subject")
    old = json.loads(req("GET", fixture.OIDC + "certs")[1])["keys"]
    keys = {k["kid"] for k in old if k.get("use") == "sig"}
    check(keys, "source signing keys")
    fixture.clear_sessions(admin, user, password, session)
    fixture.replace_signer(req, admin, keys)


def main() -> None:
    check(os.listdir("/sys/class/net") == ["lo"], "network namespace")
    data = json.loads(input())
    host = data["host"]
    gate.check_host(host, restored=True)
    rid = UUID(data["rid"])
    uid = UUID(data["uid"])
    subject = str(UUID(data["subject"]))
    url = fixture.db_url(25060, fixture.MIG, data["migrator"]).set(host=host)
    engine = create_engine(url, hide_parameters=True)
    with engine.connect() as db:
        check(dr.markers(db, rid) == ["recovery.before"], "restore boundary")
        check(gate.check_source(db) == subject, "mapping")
    os.environ["COPY_ADMIN"] = data.pop("admin")
    isolate(subject, data.pop("fresh"), data["session"])
    with engine.begin() as db:
        db.exec_driver_sql("UPDATE identity.sessions SET revoked_at=now() WHERE revoked_at IS NULL")
        check(
            not db.exec_driver_sql(
                "SELECT count(*) FROM identity.sessions WHERE revoked_at IS NULL"
            ).scalar_one(),
            "active sessions",
        )
        result = db.execute(
            text(
                "UPDATE identity.users SET issuer=:new "
                "WHERE issuer=:old AND id=:id AND subject=:sub AND active"
            ),
            dict(new=fixture.COPY, old=dr.ISSUER, id=uid, sub=subject),
        )
        check(result.rowcount == 1, "remap")
        db.execute(
            text(
                "INSERT INTO system.audit_logs(action,target_type,target_id,request_id) "
                "VALUES ('recovery.remap','user',:id,gen_random_uuid())"
            ),
            dict(id=uid),
        )
        dr.ISSUER = fixture.COPY
        dr.check_identity(db)
        dr.check_runtime(db)
    print("ISOLATED", flush=True)
    tokens = json.loads(input())
    runtime = fixture.db_url(25060, fixture.APP, data["app"]).set(host=host)
    app = fixture.application(runtime, fixture.COPY)
    request = fixture.api_check(app, uid, lambda: tokens, {"access_token": data["old"]}, None)
    with engine.connect() as db:
        row = db.execute(
            text("SELECT actor_id,target_id,action FROM system.audit_logs WHERE request_id=:id"),
            dict(id=request),
        ).one()
        check(tuple(row) == (uid, uid, "identity.read_self"), "copy audit")
    print(request, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Copy verification stopped ({type(exc).__name__})")
