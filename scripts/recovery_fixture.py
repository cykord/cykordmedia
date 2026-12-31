"""Synthetic service recovery inside the offline runner. No remote endpoint arguments."""

import json
import os
import secrets
import ssl
import sys
import time
import traceback
from http.client import HTTPSConnection
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode
from uuid import UUID

import psycopg
from app import create_app
from app.identity import open_session
from flask import g
from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from werkzeug.serving import WSGIRequestHandler, make_server

from scripts import staging_identity as identity
from scripts import staging_profile as mapping
from scripts import staging_recovery as recovery
from scripts.keycloak_setup import realm
from scripts.keycloak_trial import check, local_client

CA = "/tls/localhost.pem"
NAME = "cykord-staging"
ROOT = "/admin/realms/" + NAME
BASE = "/realms/" + NAME
OIDC = BASE + "/protocol/openid-connect/"
ME = "/api/v1/users/me"
MIG = "cykord_migrator"
KC = "keycloak_app"
APP = "cykord_app"
SOURCE = "https://127.0.0.1:8443" + BASE
COPY = "https://127.0.0.1:9443" + BASE


def signal(step):
    print(step, flush=True)
    check(input() == "OK", "orchestrator")


def password():
    return secrets.token_urlsafe(32)


def db_url(port, user, pw):
    database = {KC: "keycloak_staging", "postgres": "postgres"}.get(user, "cykord_staging")
    return URL.create(
        "postgresql+psycopg",
        username=user,
        password=pw,
        host="127.0.0.1",
        port=port,
        database=database,
        query=dict(
            sslmode="verify-full", sslrootcert="/db.pem", gssencmode="disable", connect_timeout="3"
        ),
    )


def setup(port):
    for _ in range(40):
        try:
            conn = psycopg.connect(
                host="127.0.0.1",
                port=port,
                user="postgres",
                password=os.environ["POSTGRES_PASSWORD" if port == 5432 else "COPY_PG"],
                dbname="postgres",
                sslmode="verify-full",
                sslrootcert="/db.pem",
                autocommit=True,
            )
            break
        except psycopg.OperationalError:
            time.sleep(1)
    else:
        raise SystemExit("PostgreSQL readiness failed")
    passwords = {
        MIG: password(),
        APP: password(),
        KC: os.environ["SOURCE_KC" if port == 5432 else "COPY_KC"],
    }
    with conn:
        check(
            conn.pgconn.ssl_in_use and conn.info.server_version // 10000 == 17,
            "database TLS/version",
        )
        system = conn.execute("select system_identifier from pg_control_system()").fetchone()[0]
        for role, pw in passwords.items():
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(pw)
                )
            )
        for database in ["defaultdb", "cykord_staging", "keycloak_staging"]:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            conn.execute(
                sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
                    sql.Identifier(database)
                )
            )
        conn.execute("GRANT CONNECT ON DATABASE cykord_staging TO cykord_migrator,cykord_app")
        conn.execute("GRANT CONNECT ON DATABASE keycloak_staging TO keycloak_app")
    if port == 5432:
        for user in [MIG, KC]:
            url = db_url(port, user, passwords[user])
            with create_engine(
                url.set(username="postgres", password=os.environ["POSTGRES_PASSWORD"])
            ).begin() as c:
                if user == MIG:
                    c.exec_driver_sql("GRANT CREATE ON DATABASE cykord_staging TO cykord_migrator")
                else:
                    c.exec_driver_sql("CREATE SCHEMA keycloak AUTHORIZATION keycloak_app")
        with create_engine(db_url(port, MIG, passwords[MIG])).begin() as c:
            identity.upgrade(c, identity.reviewed_revision())
        with create_engine(
            db_url(port, "postgres", os.environ["POSTGRES_PASSWORD"]).set(database="cykord_staging")
        ).begin() as c:
            c.exec_driver_sql("REVOKE CREATE ON DATABASE cykord_staging FROM cykord_migrator")
    return system, {u: db_url(port, u, pw) for u, pw in passwords.items()}


def provider(copy, pw):
    port = 9443 if copy else 8443
    api, admin, login = local_client(
        port,
        CA,
        NAME,
        pw,
        "recovery-only" if copy else "cykord-bootstrap",
        os.environ["COPY_ADMIN" if copy else "SOURCE_ADMIN"],
        "studio-demo",
    )
    for _ in range(90):
        try:
            api("GET", "/realms/master/.well-known/openid-configuration")
            return api, admin, login
        except (ConnectionError, TimeoutError):
            time.sleep(1)
    raise SystemExit("Provider startup failed")


def bootstrap(admin):
    (user,) = admin("GET", "/admin/realms/master/users?username=cykord-bootstrap&exact=true")
    admin("PUT", "/admin/realms/master/users/" + user["id"], {"enabled": False}, 204)


def seed(pw):
    req, admin, login = provider(False, pw)
    config = realm(str(UUID(bytes=secrets.token_bytes(16))), pw)
    config.update(realm=NAME, accessTokenLifespan=600)
    config["users"][0]["realmRoles"] = ["offline_access"]
    config["users"].append(
        dict(
            username="staging-operator",
            enabled=True,
            credentials=[
                dict(
                    type="otp",
                    secretData=json.dumps(dict(value=secrets.token_hex(10))),
                    credentialData=json.dumps(
                        dict(subType="totp", digits=6, counter=0, period=30, algorithm="HmacSHA1")
                    ),
                )
            ],
        )
    )
    admin("POST", "/admin/realms", config, 201)
    (demo,) = admin("GET", ROOT + "/users?username=studio-demo&exact=true")
    live = login()
    offline = login(scope="openid offline_access")
    keys = {k["kid"] for k in json.loads(req("GET", OIDC + "certs")[1])["keys"]}
    bootstrap(admin)
    print("Source PKCE, online and offline credentials issued.", flush=True)
    return demo["id"], live, offline, keys


def application(url, issuer):
    config = dict(
        APP_ENV="staging",
        SECRET_KEY=password(),
        DATABASE_URL=url.render_as_string(hide_password=False),
        API_ISSUER=issuer,
        API_AUDIENCE="cykord-api",
        API_JWKS_URL=issuer + "/protocol/openid-connect/certs",
        API_JWKS_CA=CA,
    )
    app = create_app(config)
    app.logger.setLevel("WARNING")
    return app


def isolate(subject, live, offline, keys):
    fresh = password()
    req, admin, login = provider(True, fresh)
    identity_doc = json.loads(req("GET", BASE + "/.well-known/openid-configuration")[1])
    check(
        identity_doc["issuer"] == COPY
        and "S256" in identity_doc["code_challenge_methods_supported"],
        "discovery",
    )
    user = ROOT + "/users/" + subject
    check(admin("GET", user)["username"] == "studio-demo", "same subject")
    (client,) = admin("GET", ROOT + "/clients?clientId=cykord-desktop")
    sessions = user + "/offline-sessions/" + client["id"]
    check(admin("GET", sessions), "restored offline grant")
    clear_sessions(admin, user, fresh, live["session_state"])
    for credentials in [live, offline]:
        _, body = req(
            "POST",
            OIDC + "token",
            urlencode(
                dict(
                    grant_type="refresh_token",
                    client_id="cykord-desktop",
                    refresh_token=credentials["refresh_token"],
                )
            ),
            {"Content-Type": "application/x-www-form-urlencoded"},
            400,
        )
        check(json.loads(body).get("error") == "invalid_grant", "restored refresh denied")
    replace_signer(req, admin, keys)
    print(
        "Copy sessions, offline grants, refresh rejection, "
        "password reset and signing isolation passed.",
        flush=True,
    )
    return login


def clear_sessions(admin, user, password, session):
    root = ROOT
    users = admin("GET", root + "/users")
    check({u["username"] for u in users} == {"studio-demo", "staging-operator"}, "users")
    prior = admin("GET", user + "/sessions")
    check(any(record["id"] == session for record in prior), "pre-restore session missing")
    admin("POST", root + "/logout-all", None, 200)
    clients = admin("GET", root + "/clients")
    check(any(c["clientId"] == "cykord-desktop" for c in clients), "desktop")
    for account in users:
        path = root + "/users/" + str(UUID(account["id"]))
        for client in clients:
            offline = path + "/offline-sessions/" + str(UUID(client["id"]))
            for record in admin("GET", offline):
                sid = str(UUID(record["id"]))
                admin("DELETE", root + "/sessions/" + sid + "?isOffline=true", None, 204)
            check(not admin("GET", offline), "offline grant removal")
        check(not admin("GET", path + "/sessions"), "session removal")
    admin(
        "PUT", user + "/reset-password", dict(type="password", value=password, temporary=False), 204
    )


def replace_signer(req, admin, keys):
    old = admin("GET", ROOT + "/keys")["keys"]
    check(keys <= {k["kid"] for k in old}, "original keys present on copy")
    admin(
        "POST",
        ROOT + "/components",
        dict(
            name="recovery-signer",
            parentId=admin("GET", ROOT)["id"],
            providerId="rsa-generated",
            providerType="org.keycloak.keys.KeyProvider",
            config=dict(
                priority=["250"],
                enabled=["true"],
                active=["true"],
                algorithm=["RS256"],
                keySize=["2048"],
            ),
        ),
        201,
    )
    for component in {
        k["providerId"] for k in old if k.get("use") == "SIG" or k["algorithm"] == "RS256"
    }:
        admin("DELETE", ROOT + "/components/" + component, None, 204)
    published = json.loads(req("GET", OIDC + "certs")[1])["keys"]
    check(
        any(k.get("alg") == "RS256" for k in published)
        and all(k["kid"] not in keys for k in published if k.get("use") == "sig"),
        "independent signer",
    )
    (operator,) = admin("GET", "/admin/realms/master/users?username=recovery-only&exact=true")
    admin("PUT", "/admin/realms/master/users/" + operator["id"], {"enabled": False}, 204)


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


def api_check(app, uid, login, live, cookie):
    server = make_server(
        "127.0.0.1", 0, app, request_handler=Quiet, ssl_context=(CA, "/tls/localhost.key")
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def read(status, path=ME, bearer=None, session=None):
        conn = HTTPSConnection(
            "127.0.0.1",
            server.server_port,
            context=ssl.create_default_context(cafile=CA),
            timeout=10,
        )
        headers = {}
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        if session:
            headers["Cookie"] = "session=" + session
        try:
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            data = json.loads(response.read())
            check(response.status == status, "profile " + str(response.status))
            if status == 200 and path == ME:
                check(data == dict(id=str(uid), display_name="Studio Demo"), "original profile")
            return UUID(response.getheader("X-Request-ID"))
        finally:
            conn.close()

    try:
        read(200, "/api/v1/health")
        read(401)
        read(401, bearer=live["access_token"])
        read(401, session=cookie)
        new = login()
        read(401, bearer=new["id_token"])
        return read(200, bearer=new["access_token"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def restored(db, copy, subject, uid, rid, live, offline, keys, cookie, before, t0):
    target = create_engine(copy[MIG])
    with target.begin() as c:
        identity.verify_objects(c)
        recovery.check_identity(c)
        check(recovery.markers(c, rid) == ["recovery.before"], "marker boundary")
        check(
            c.scalar(
                text("SELECT occurred_at FROM system.audit_logs WHERE request_id=:id"), dict(id=rid)
            )
            == before,
            "marker timestamp",
        )
    with create_engine(copy[APP]).connect() as c:
        recovery.check_runtime(c)
    with create_engine(copy[KC]).connect() as c:
        recovery.check_keycloak(c)
    print(
        "Restored revision, permissions, nine CONNECT boundaries, "
        "marker, OTP and disabled bootstrap passed.",
        flush=True,
    )
    signal("START_COPY")
    login = isolate(subject, live, offline, keys)
    with target.begin() as c:
        check(
            c.exec_driver_sql(
                "UPDATE identity.sessions SET revoked_at=now() WHERE revoked_at IS NULL"
            ).rowcount
            == 1,
            "session revocation",
        )
        result = c.execute(
            text(
                "UPDATE identity.users SET issuer=:new "
                "WHERE issuer=:old AND id=:id AND subject=:sub AND active"
            ),
            dict(new=COPY, old=SOURCE, id=uid, sub=subject),
        )
        check(result.rowcount == 1, "issuer remap")
        c.execute(
            text(
                "INSERT INTO system.audit_logs(action,target_type,target_id,request_id) "
                "VALUES ('recovery.remap','user',:id,gen_random_uuid())"
            ),
            dict(id=uid),
        )
        recovery.ISSUER = COPY
        recovery.check_identity(c)
    request = api_check(application(copy[APP], COPY), uid, login, live, cookie)
    with target.connect() as c:
        row = c.execute(
            text("SELECT actor_id,target_id,action FROM system.audit_logs WHERE request_id=:id"),
            dict(id=request),
        ).one()
        check(tuple(row) == (uid, uid, "identity.read_self"), "copy audit")
    with db.connect() as c:
        check(not recovery.markers(c, request), "source audit absent")
        check(recovery.markers(c, rid) == ["recovery.before", "recovery.after"], "source markers")
        recovery.ISSUER = SOURCE
        recovery.check_identity(c)
        check(
            c.exec_driver_sql(
                "SELECT count(*) FROM identity.sessions WHERE revoked_at IS NULL"
            ).scalar_one()
            == 1,
            "source session unchanged",
        )
        end = c.scalar(text("SELECT clock_timestamp()"))
    elapsed = (end - t0).total_seconds()
    gap = (t0 - before).total_seconds()
    check(0 <= elapsed <= 3600 and 0 <= gap <= 900, "time objectives")
    print(
        "Health 200. Anonymous, source token, old cookie and ID token 401. "
        "Fresh PKCE 200. Copy-only audit",
        request,
    )
    print(
        f"Local recovery {elapsed:.2f}s, synthetic marker gap {gap:.2f}s. "
        f"T0 {t0.isoformat()} T1 {end.isoformat()}"
    )


def main(rid):
    check(
        Path("/.dockerenv").exists()
        and {
            x.parent.name
            for x in Path("/sys/class/net").glob("*/flags")
            if int(x.read_text(), 16) & 1
        }
        == {"lo"},
        "offline namespace",
    )
    source_id, source = setup(5432)
    signal("START_SOURCE")
    subject, live, offline, keys = seed(password())
    mapping.ISSUER = recovery.ISSUER = SOURCE
    db = create_engine(source[MIG])
    with db.begin() as c:
        uid = mapping.grant(c.connection.driver_connection, subject)
        recovery.check_identity(c)
    app = application(source[APP], SOURCE)
    with app.test_request_context("/"):
        g.request_id = str(UUID(bytes=secrets.token_bytes(16)))
        with app.extensions["engine"].begin() as c:
            open_session(c, uid)
        from flask import session

        cookie = app.session_interface.get_signing_serializer(app).dumps(dict(session))
    client = app.test_client()
    client.set_cookie("session", cookie)
    check(client.get(ME).status_code == 200, "source session")
    check(
        app.test_client()
        .get(ME, headers={"Authorization": "Bearer " + live["access_token"]})
        .status_code
        == 200,
        "source bearer",
    )
    with db.connect() as c:
        recovery.stamp(c, rid, "recovery.before")
        before = c.scalar(
            text(
                "SELECT occurred_at FROM system.audit_logs WHERE request_id=:id "
                "AND action='recovery.before'"
            ),
            {"id": rid},
        )
    signal("SNAPSHOT")
    with db.connect() as c:
        recovery.stamp(c, rid, "recovery.after")
        t0 = c.scalar(text("SELECT clock_timestamp()"))
    print("Source snapshots completed. Recovery timer started.", flush=True)
    signal("CREATE_COPY")
    copy_id, copy = setup(5433)
    check(copy_id != source_id, "distinct clusters")
    for ca, pw, reason in [
        (CA, copy[MIG].password, "certificate verify failed"),
        ("/db.pem", source[MIG].password, "password authentication failed"),
    ]:
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=5433,
                user=MIG,
                dbname="cykord_staging",
                password=pw,
                sslmode="verify-full",
                sslrootcert=ca,
                connect_timeout=3,
            ):
                raise SystemExit("Unexpected insecure database access")
        except psycopg.OperationalError as exc:
            check(reason in str(exc), "negative DB control: " + reason)
    print("Wrong TLS root and original credentials refused.", flush=True)
    signal("RESTORE")
    restored(db, copy, subject, uid, rid, live, offline, keys, cookie, before, t0)


if __name__ == "__main__":
    try:
        main(UUID(sys.argv[1]))
    except Exception as exc:
        print(
            type(exc).__name__,
            [
                (Path(f.filename).name, f.lineno)
                for f in traceback.extract_tb(exc.__traceback__)
                if f.filename.startswith("/trial/scripts")
            ],
            flush=True,
        )
        raise SystemExit(1) from None
