import os
from secrets import token_hex
from time import time
from uuid import uuid4

import jwt
import pytest
from app import create_app
from app.identity import open_session
from cryptography.hazmat.primitives.asymmetric import rsa
from flask import jsonify
from sqlalchemy import text

ME = "/api/v1/users/me"
LOGOUT = "/api/v1/auth/logout"


def test_unconfigured_provider_rejects_bearer_and_anonymous():
    app = create_app(
        {"APP_ENV": "test", "SECRET_KEY": token_hex(), "TEST_DB_PASSWORD": token_hex()}
    )
    client = app.test_client()
    assert client.get(ME).status_code == 401
    assert client.get(ME, headers={"Authorization": "Bearer rejected"}).status_code == 401
    assert client.post(LOGOUT).status_code == 401


@pytest.mark.skipif(os.getenv("CHECK_LOCAL_DB") != "1", reason="Requires migrated test database")
def test_roles_session_and_logout(caplog, monkeypatch):
    issuer = "https://issuer.invalid"
    app = create_app(
        dict(
            os.environ,
            APP_ENV="test",
            API_ISSUER=issuer,
            API_AUDIENCE="studio-api",
            API_JWKS_URL=issuer + "/keys",
        )
    )
    engine = app.extensions["engine"]
    subject = uuid4().hex
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    monkeypatch.setattr(
        app.extensions["verify_bearer"].keys,
        "fetch_data",
        lambda: {"keys": [jwk | {"kid": "test"}]},
    )
    bearer = jwt.encode(
        {
            "iss": issuer,
            "sub": subject,
            "aud": "studio-api",
            "iat": int(time()),
            "exp": int(time()) + 120,
        },
        key,
        algorithm="RS256",
        headers={"kid": "test"},
    )
    with engine.begin() as conn:
        uid = conn.scalar(
            text("""
            INSERT INTO identity.users(issuer,subject,display_name,active)
            VALUES (:issuer, :subject,'Studio',true) RETURNING id
        """),
            {"subject": subject, "issuer": issuer},
        )

    @app.post("/test-login")
    def test_login():
        with engine.begin() as conn:
            return jsonify(csrf=open_session(conn, uid))

    client = app.test_client()
    headers = {"Authorization": f"Bearer {bearer}"}
    assert client.get(ME, headers=headers).status_code == 403
    with engine.begin() as conn:
        role = conn.scalar(
            text("INSERT INTO identity.roles(code) VALUES (:code) RETURNING id"), {"code": subject}
        )
        conn.execute(
            text(
                "INSERT INTO identity.permissions(code) VALUES ('users.read_self') "
                "ON CONFLICT DO NOTHING"
            )
        )
        conn.execute(
            text(
                "INSERT INTO identity.role_permissions(role_id,permission_id) "
                "SELECT :role,id FROM identity.permissions WHERE code='users.read_self'"
            ),
            {"role": role},
        )
        conn.execute(
            text("INSERT INTO identity.user_roles(user_id,role_id) VALUES (:uid,:role)"),
            {"uid": uid, "role": role},
        )
    own = {"id": str(uid), "display_name": "Studio"}
    assert client.get(ME, headers=headers).json == own
    assert client.get(ME, headers={"Authorization": "Bearer expired"}).status_code == 401
    csrf = client.post("/test-login").json["csrf"]
    cookie = client.get_cookie("session")
    assert cookie.secure and cookie.http_only and cookie.same_site == "Lax"
    assert client.get(ME).json == own
    assert client.post(LOGOUT, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    assert client.post(LOGOUT, headers={"X-CSRF-Token": csrf}).status_code == 204
    client.set_cookie("session", cookie.value)
    assert client.get(ME).status_code == 401
    assert all(value not in caplog.text for value in (bearer, csrf, cookie.value))
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM system.audit_logs WHERE actor_id=:uid"), {"uid": uid}
            )
            == 4
        )
    client.post("/test-login")
    with engine.begin() as conn:
        conn.execute(
            text("""
            UPDATE identity.sessions
            SET created_at=now()-interval '2 days', expires_at=now()-interval '1 day'
            WHERE user_id=:uid AND revoked_at IS NULL
        """),
            {"uid": uid},
        )
    assert client.get(ME).status_code == 401

    # A disabled application identity must lose both paths even before token expiry.
    client.post("/test-login")
    assert client.get(ME).json == own
    assert client.get(ME, headers=headers).json == own
    with engine.begin() as conn:
        conn.execute(text("UPDATE identity.users SET active=false WHERE id=:uid"), {"uid": uid})
    assert client.get(ME).status_code == 401
    assert client.get(ME, headers=headers).status_code == 401
    assert bearer not in caplog.text
