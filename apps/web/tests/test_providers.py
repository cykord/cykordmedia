from secrets import token_hex
from time import time
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import jwt
import pytest
from app import create_app
from app.providers import AccessTokens
from app.storage import PrivateStorage
from cryptography.hazmat.primitives.asymmetric import rsa


def settings():
    return {"APP_ENV": "test", "TEST_DB_PASSWORD": token_hex(), "SECRET_KEY": token_hex()}


def test_offline_r2(caplog):
    account, access, secret = token_hex(16), token_hex(12), token_hex()
    app = create_app(
        settings()
        | {
            "R2_ACCOUNT_ID": account,
            "R2_PRIVATE_BUCKET": "studio-test",
            "R2_ACCESS_KEY_ID": access,
            "R2_SECRET_ACCESS_KEY": secret,
        }
    )
    project, version = uuid4(), uuid4()
    storage = PrivateStorage(lambda actor, item: project, app.extensions["sign_private_get"])
    grant = storage.download(uuid4(), version, 30)
    url = urlsplit(grant.url)
    assert url.scheme == "https" and url.hostname == f"{account}.r2.cloudflarestorage.com"
    assert url.path == f"/studio-test/projects/{project}/versions/{version}"
    query = parse_qs(url.query)
    assert query["X-Amz-Expires"] == ["30"] and query["X-Amz-Signature"]
    assert secret not in grant.url
    for value in (access, secret, grant.url):
        assert value not in repr(grant) + caplog.text


def test_signed_access_tokens(monkeypatch):
    issuer = "https://issuer.invalid/"
    verifier = AccessTokens(issuer, "api", issuer + "keys")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    monkeypatch.setattr(verifier.keys, "fetch_data", lambda: {"keys": [jwk | {"kid": "test"}]})
    claims = {
        "iss": issuer,
        "sub": "alice",
        "aud": "api",
        "exp": int(time()) + 120,
        "iat": int(time()),
    }

    def signed(overrides):
        return jwt.encode(claims | overrides, key, algorithm="RS256", headers={"kid": "test"})

    assert verifier(signed({})) == (issuer, "alice")
    for changes in [{"exp": 1}, {"aud": "desktop"}, {"iss": "https://other.invalid"}, {"sub": ""}]:
        assert verifier(signed(changes)) is None
    assert verifier("malformed") is None


@pytest.mark.parametrize(
    "partial", [{"API_ISSUER": "https://issuer.invalid"}, {"R2_PRIVATE_BUCKET": "test"}]
)
def test_partial_settings_rejected(partial):
    with pytest.raises(ValueError):
        create_app(settings() | partial)


def test_signing_key_transition(monkeypatch):
    """Check published key sets offline, independent of the provider's cache timing."""
    issuer = "https://issuer.invalid/"
    verifier = AccessTokens(issuer, "api", issuer + "keys")
    keys = {
        kid: rsa.generate_private_key(public_exponent=65537, key_size=2048)
        for kid in ("old", "new")
    }
    published = ["old"]

    def fetch():
        return {
            "keys": [
                jwt.algorithms.RSAAlgorithm.to_jwk(keys[kid].public_key(), as_dict=True)
                | {"kid": kid}
                for kid in published
            ]
        }

    monkeypatch.setattr(verifier.keys, "fetch_data", fetch)
    now = int(time())
    claims = {"iss": issuer, "sub": "demo", "aud": "api", "iat": now, "exp": now + 120}
    old, new = [
        jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})
        for kid, key in keys.items()
    ]
    assert verifier(old) == (issuer, "demo")
    assert verifier(new) is None
    published.append("new")
    verifier.keys.get_jwk_set(refresh=True)
    assert verifier(old) == verifier(new) == (issuer, "demo")
    published.remove("old")
    verifier.keys.get_jwk_set(refresh=True)
    assert verifier(old) is None
    assert verifier(new) == (issuer, "demo")
