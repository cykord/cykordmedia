import time
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from scripts.staging_login import CLIENT, ISSUER, validate


@pytest.fixture(scope="module")
def key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.mark.parametrize(
    "change",
    [{}, {"preferred_username": "staging-operator"}, {"azp": "other"}, {"aud": CLIENT}],
)
def test_demo_only(key, change):
    claims = {
        "sub": str(uuid4()),
        "iss": ISSUER,
        "aud": "cykord-api",
        "azp": CLIENT,
        "preferred_username": "studio-demo",
        "iat": int(time.time()),
        "exp": int(time.time()) + 120,
    }

    def sign(fields):
        return jwt.encode(fields, key, algorithm="RS256", headers={"kid": "trial"})

    with patch("jwt.PyJWKClient.get_signing_key_from_jwt") as lookup:
        lookup.return_value.key = key.public_key()
        access = sign(claims | change)
        identity = sign(claims | {"aud": CLIENT})
        if change:
            with pytest.raises(ValueError):
                validate(access, identity)
        else:
            validate(access, identity)
            with pytest.raises(ValueError):
                validate(access, access)


def test_hosted_smoke():
    from unittest.mock import call

    from scripts.staging_login import smoke

    with (
        patch("scripts.staging_login.validate") as verify,
        patch("scripts.staging_profile.profile") as profile,
        patch("scripts.staging_profile.grant") as grant,
    ):
        verify.side_effect = ValueError
        with pytest.raises(ValueError):
            smoke("access", "identity")
        profile.assert_not_called()
        verify.side_effect = None
        smoke("access", "identity")
        assert profile.call_args_list == [
            call(None, 401),
            call("identity", 401),
            call("access", 200),
        ]
        grant.assert_not_called()


@pytest.mark.parametrize("name,valid", [("Studio Demo", True), ("Other", False)])
def test_smoke_profile(name, valid):
    import json

    from scripts.staging_profile import Stop, profile

    with patch("scripts.staging_profile.https_opener") as opener:
        response = opener.return_value.open.return_value
        response.status = 200
        response.headers = {"Cache-Control": "no-store", "X-Request-ID": str(uuid4())}
        response.read.return_value = json.dumps({"id": str(uuid4()), "display_name": name})
        if valid:
            assert str(profile("access", 200)) == response.headers["X-Request-ID"]
        else:
            with pytest.raises(Stop):
                profile("access", 200)


def test_drill_uses_exact_signed_session(key):
    from scripts.managed_recovery import source_session
    from scripts.staging_identity import Stop

    subject = str(uuid4())
    claims = dict(
        sub=subject,
        iss=ISSUER,
        aud="cykord-api",
        azp=CLIENT,
        preferred_username="studio-demo",
        iat=int(time.time()),
        exp=int(time.time()) + 120,
    )

    def sign(**changes):
        return jwt.encode(claims | changes, key, algorithm="RS256", headers={"kid": "trial"})

    with patch("jwt.PyJWKClient.get_signing_key_from_jwt") as lookup:
        lookup.return_value.key = key.public_key()
        identity = sign(aud=CLIENT)
        for sid in ("session-opaque_123", str(uuid4()).upper()):
            assert source_session(sign(sid=sid), identity, subject) == sid
        for bad in (
            sign(),
            sign(sid=""),
            sign(sid=42),
            sign(sid="bad\nvalue"),
            sign(sid="x", azp="other"),
            sign(sid="x", sub=str(uuid4())),
            identity,
        ):
            with pytest.raises(Stop):
                source_session(bad, identity, subject)
        with pytest.raises(Stop):
            source_session(sign(sid="abc"), sign(sid="abc"), subject)
