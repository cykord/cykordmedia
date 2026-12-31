"""Live, isolated provider exercise. Invoke only via scripts/keycloak_trial.sh."""

import json
import os
import secrets
import ssl
import time
import traceback
from base64 import urlsafe_b64encode
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPSConnection
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import jwt
from app import create_app
from sqlalchemy import text

from scripts.keycloak_setup import realm


class LoginForm(HTMLParser):
    action = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        if tag == "form" and fields.get("id") == "kc-form-login":
            self.action = fields.get("action") or ""


def check(ok: object, label: str) -> None:
    if not ok:
        raise SystemExit(f"Trial failed: {label}")


def local_client(
    port: int,
    ca: str,
    name: str,
    password: str,
    admin_user: str,
    admin_password: str,
    username: str = "trial-user",
):
    ctx = ssl.create_default_context(cafile=ca)
    origin = f"https://127.0.0.1:{port}"
    oidc = "/realms/" + name + "/protocol/openid-connect/"

    def request(method: str, path: str, data=None, headers=None, status=200):
        conn = HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
        try:
            conn.request(method, path, data, headers or {})
            response = conn.getresponse()
            body = response.read().decode()
            check(
                response.status == status, f"{method} {path.split('?')[0]} HTTP {response.status}"
            )
            return response, body
        finally:
            conn.close()

    def token(path: str, **params: str) -> dict:
        return json.loads(
            request(
                "POST",
                path,
                urlencode(params),
                {"Content-Type": "application/x-www-form-urlencoded"},
            )[1]
        )

    def admin(method: str, path: str, data=None, status=200):
        access = token(
            "/realms/master/protocol/openid-connect/token",
            grant_type="password",
            client_id="admin-cli",
            username=admin_user,
            password=admin_password,
        )
        headers = {
            "Authorization": "Bearer " + access["access_token"],
            "Content-Type": "application/json",
        }
        _, body = request(
            method, path, json.dumps(data) if data is not None else None, headers, status
        )
        return json.loads(body) if body else None

    def login(disabled=False, scope="openid"):
        verifier = secrets.token_urlsafe(48)
        redirect = "http://127.0.0.1:49177/callback"
        state = secrets.token_urlsafe(24)
        challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip("=")
        params = dict(client_id="cykord-desktop", redirect_uri=redirect)
        query = urlencode(
            dict(
                **params,
                state=state,
                scope=scope,
                response_type="code",
                code_challenge=challenge,
                code_challenge_method="S256",
            )
        )
        response, page = request("GET", oidc + "auth?" + query)
        form = LoginForm()
        form.feed(page)
        check(form.action.startswith(origin + "/realms/" + name + "/"), "local form")
        cookies = "; ".join(
            v.split(";", 1)[0] for k, v in response.getheaders() if k.lower() == "set-cookie"
        )
        response, page = request(
            "POST",
            form.action[len(origin) :],
            urlencode(dict(username=username, password=password)),
            {"Cookie": cookies, "Content-Type": "application/x-www-form-urlencoded"},
            200 if disabled else 302,
        )
        if disabled:
            check(
                not response.getheader("Location") and "disabled" in page.lower(),
                "disabled login rejection",
            )
            return {}
        location = response.getheader("Location", "")
        check(location.startswith(redirect + "?"), "callback origin")
        args = parse_qs(urlsplit(location).query)
        check(args["state"] == [state], "callback state")
        return token(
            oidc + "token",
            **params,
            grant_type="authorization_code",
            code=args["code"][0],
            code_verifier=verifier,
        )

    return request, admin, login


def main() -> None:
    port = int(os.environ["TRIAL_PORT"])
    ca = os.environ["TRIAL_CA"]
    origin = f"https://127.0.0.1:{port}"
    name = "trial-" + uuid4().hex
    root = "/admin/realms/" + name
    issuer = origin + "/realms/" + name
    oidc = "/realms/" + name + "/protocol/openid-connect/"
    subject = str(uuid4())
    password = secrets.token_urlsafe(32)

    request, admin, login = local_client(
        port, ca, name, password, "trial-admin", os.environ["KC_BOOTSTRAP_ADMIN_PASSWORD"]
    )
    config = realm(subject, password)
    config.update(realm=name, accessTokenLifespan=48)
    config["users"][0].update(username="trial-user", email="trial@example.invalid")
    admin("POST", "/admin/realms", config, 201)
    (user,) = admin("GET", root + "/users?username=trial-user&exact=true")
    subject = user["id"]
    user_path = root + "/users/" + subject
    print("Disposable realm ready over verified TLS.", flush=True)

    app = create_app(
        dict(
            APP_ENV="test",
            TEST_DB_PORT=os.environ["TEST_DB_PORT"],
            TEST_DB_PASSWORD=os.environ["TEST_DB_PASSWORD"],
            SECRET_KEY=secrets.token_hex(32),
            API_ISSUER=issuer,
            API_AUDIENCE="cykord-api",
            API_JWKS_URL=origin + oidc + "certs",
            API_JWKS_CA=ca,
        )
    )
    app.logger.setLevel("WARNING")
    client = app.test_client()
    engine = app.extensions["engine"]

    def profile(bearer: str) -> int:
        result = client.get("/api/v1/users/me", headers={"Authorization": "Bearer " + bearer})
        if result.status_code == 200:
            check(result.json["id"] == str(uid), "profile identity")
        return result.status_code

    original = login()
    old = original["access_token"]
    with engine.begin() as db:
        uid = db.scalar(
            text(
                "INSERT INTO identity.users(issuer,subject,display_name,active) "
                "VALUES (:issuer,:subject,'Trial',true) RETURNING id"
            ),
            {"issuer": issuer, "subject": subject},
        )
    check(profile(old) == 403, "no role")
    with engine.begin() as db:
        role = db.scalar(text("INSERT INTO identity.roles(code) VALUES ('trial') RETURNING id"))
        db.execute(
            text(
                "INSERT INTO identity.permissions(code) VALUES ('users.read_self') "
                "ON CONFLICT DO NOTHING"
            )
        )
        db.execute(
            text(
                "INSERT INTO identity.role_permissions(role_id,permission_id) "
                "SELECT :role,id FROM identity.permissions "
                "WHERE code='users.read_self'"
            ),
            {"role": role},
        )
        db.execute(
            text("INSERT INTO identity.user_roles(user_id,role_id) VALUES (:uid,:role)"),
            dict(uid=uid, role=role),
        )
    check(profile(old) == 200 and profile(original["id_token"]) == 401, "access and ID tokens")
    print("PKCE passed. Unassigned 403, assigned 200, ID token 401.", flush=True)

    def keys():
        return {k["kid"] for k in json.loads(request("GET", oidc + "certs")[1])["keys"]}

    old_id = jwt.get_unverified_header(old)["kid"]
    realm_id = admin("GET", root)["id"]
    admin(
        "POST",
        root + "/components",
        dict(
            name="trial-next",
            parentId=realm_id,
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
    fresh = login()["access_token"]
    new_id = jwt.get_unverified_header(fresh)["kid"]
    check(new_id != old_id and {new_id, old_id} <= keys(), "overlapping keys")
    start = time.monotonic()
    while (status := profile(fresh)) != 200:
        check(status == 401 and time.monotonic() - start < 38, "normal cache recovery")
        time.sleep(2)
    check(profile(old) == 200, "old token overlap")
    print(
        f"Both keys accepted after {time.monotonic() - start:.1f}s without cache intervention.",
        flush=True,
    )
    session = login()
    current = session["access_token"]
    check(profile(current) == 200, "pre-disable access")
    admin("PUT", user_path, {"enabled": False}, 204)
    check(not admin("GET", user_path)["enabled"], "provider disabled")
    login(disabled=True)
    _, rejection = request(
        "POST",
        oidc + "token",
        urlencode(
            dict(
                grant_type="refresh_token",
                client_id="cykord-desktop",
                refresh_token=session["refresh_token"],
            )
        ),
        {"Content-Type": "application/x-www-form-urlencoded"},
        400,
    )
    check(json.loads(rejection).get("error") == "invalid_grant", "disabled refresh")
    print("Disabled login and refresh denied. Existing token HTTP", profile(current), flush=True)
    with engine.begin() as db:
        db.execute(text("UPDATE identity.users SET active=false WHERE id=:uid"), dict(uid=uid))
    check(profile(current) == 401, "local disable")
    print("Application disable denied outstanding access token.", flush=True)
    admin("PUT", user_path, {"enabled": True}, 204)
    with engine.begin() as db:
        db.execute(text("UPDATE identity.users SET active=true WHERE id=:uid"), dict(uid=uid))
    check(profile(current) == 200, "reactivation")
    expiry = jwt.decode(old, options={"verify_signature": False})["exp"]
    time.sleep(max(0, expiry + 1 - time.time()))
    check(profile(old) == 401 and profile(current) == 200, "expiry and current access")
    (old_provider,) = [
        k["providerId"]
        for k in admin("GET", root + "/keys")["keys"]
        if k["kid"] == old_id and k["algorithm"] == "RS256"
    ]
    component_path = root + "/components/" + old_provider
    component = admin("GET", component_path)
    component["config"]["enabled"] = ["false"]
    admin("PUT", component_path, component, 204)
    published = keys()
    check(old_id not in published and new_id in published, "retired key")
    check(profile(login()["access_token"]) == 200 and profile(old) == 401, "recovery")
    print("Expiry, old key retirement and fresh login recovery passed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        line = traceback.extract_tb(exc.__traceback__)[-1].lineno
        raise SystemExit(f"Trial stopped: {type(exc).__name__} at line {line}") from None
