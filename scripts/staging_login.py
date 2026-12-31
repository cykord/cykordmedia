"""Run with studio-env/bin/python -m scripts.staging_login from the project root."""

import json
import subprocess
import sys
from pathlib import Path
from threading import Event
from uuid import UUID

ISSUER = "https://cykord-staging-auth-phfya.ondigitalocean.app/realms/cykord-staging"
OIDC = ISSUER + "/protocol/openid-connect/"
CLIENT = "cykord-desktop"
ROOT = Path(__file__).resolve().parents[1]


class LoginRejected(ValueError):
    """Only fixed, non-sensitive diagnostic labels."""


def verified_claims(access: str, identity: str) -> dict[str, object]:
    import jwt
    from botocore.httpsession import get_cert_path

    from apps.web.app.providers import AccessTokens

    verify = AccessTokens(ISSUER, "cykord-api", OIDC + "certs", ca=get_cert_path(True))
    verified = verify(access)
    if not verified:
        raise LoginRejected(
            "Access token validation failed. Check issuer, keys, audience and clock."
        )
    if verify(identity) is not None:
        raise LoginRejected("ID token was accepted as an API bearer.")
    key = verify.keys.get_signing_key_from_jwt(access)
    claims = jwt.decode(access, key.key, algorithms=["RS256"], audience="cykord-api", issuer=ISSUER)
    if claims.get("azp") != CLIENT:
        raise LoginRejected("Unexpected desktop client.")
    if claims.get("preferred_username") != "studio-demo":
        raise LoginRejected("Expected the studio-demo account.")
    try:
        UUID(verified[1])
    except ValueError:
        raise LoginRejected("Unexpected staging user identifier format.") from None
    return claims


def validate(access: str, identity: str) -> str:
    return str(verified_claims(access, identity)["sub"])


def smoke(access: str, identity: str) -> None:
    from scripts.staging_profile import profile

    validate(access, identity)
    profile(None, 401)
    profile(identity, 401)
    profile(access, 200)


def login(preflight: bool, link: bool = False, hosted: bool = False) -> None:
    import httpx

    from apps.desktop.account import Provider, authorize

    web = [str(ROOT / ".venv-web/bin/python"), "-m", "scripts.staging_login"]
    subprocess.run([*web, "--dependencies"], cwd=ROOT, check=True)
    with httpx.Client(timeout=10, trust_env=False) as client:
        metadata = (
            client.get(ISSUER + "/.well-known/openid-configuration").raise_for_status().json()
        )
        expected = {
            "issuer": ISSUER,
            "authorization_endpoint": OIDC + "auth",
            "token_endpoint": OIDC + "token",
            "jwks_uri": OIDC + "certs",
        }
        if any(metadata.get(k) != v for k, v in expected.items()) or "S256" not in metadata.get(
            "code_challenge_methods_supported", []
        ):
            raise ValueError("Discovery mismatch")
        if preflight:
            print("Staging HTTPS discovery, S256 and local dependencies verified.")
            return
        credentials = []
        if link:
            import warnings
            from getpass import GetPassWarning, getpass

            if not sys.stdin.isatty():
                raise RuntimeError("Interactive terminal required")
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("cykord_migrator staging password (hidden): ")
            if not password:
                raise ValueError("Missing password")
            credentials.append(password)
            print("Sign in as studio-demo with the current staging password.", flush=True)
        provider = Provider(
            CLIENT,
            OIDC + "auth?prompt=login&login_hint=studio-demo",
            OIDC + "token",
            "openid profile",
        )
        code, redirect, verifier = authorize(provider, Event())
        response = (
            client.post(
                provider.token,
                data={
                    "client_id": CLIENT,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect,
                    "code": code,
                    "code_verifier": verifier,
                },
            )
            .raise_for_status()
            .json()
        )
        if response["token_type"].lower() != "bearer":
            raise ValueError("Unexpected token type")
        subprocess.run(
            (
                [web[0], "-m", "scripts.staging_profile"]
                if link
                else [*web, "--check-profile" if hosted else "--validate"]
            ),
            cwd=ROOT,
            input=json.dumps([response["access_token"], response["id_token"], *credentials]),
            text=True,
            check=True,
        )
        print("Verified studio-demo, desktop PKCE, API access token and ID-token rejection.")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--link"]:
            login(False, link=True)
        elif sys.argv[1:] == ["--smoke"]:
            login(False, hosted=True)
        elif sys.argv[1:] == ["--check-profile"]:
            smoke(*json.load(sys.stdin))
        elif sys.argv[1:] == ["--validate"]:
            validate(*json.load(sys.stdin))
        elif sys.argv[1:] == ["--dependencies"]:
            from apps.web.app.providers import AccessTokens  # noqa: F401
        elif sys.argv[1:] in ([], ["--preflight"]):
            login(bool(sys.argv[1:]))
        else:
            sys.exit("Unknown check")
    except Exception as exc:
        sys.exit(f"Staging sign-in stopped ({type(exc).__name__}). No credentials printed.")
