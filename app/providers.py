"""Optional provider adapters. No environment fallbacks to machine credentials."""

import re
import ssl
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

import jwt
from botocore.client import BaseClient
from botocore.config import Config
from botocore.session import get_session
from flask import Flask


def https(value: str) -> str:
    url = urlsplit(value)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.fragment
        or url.query
    ):
        raise ValueError("Provider requires an HTTPS URL without credentials or query")
    return value


class AccessTokens:
    """Validate audience-specific RS256 API access tokens, never client ID tokens."""

    def __init__(self, issuer: str, audience: str, jwks: str, ca: str | None = None) -> None:
        self.issuer = https(issuer)
        self.audience = audience
        self.keys = jwt.PyJWKClient(
            https(jwks),
            timeout=4,
            ssl_context=ssl.create_default_context(cafile=ca) if ca else None,
        )

    def __call__(self, token: str) -> tuple[str, str] | None:
        if len(token) > 8192:
            return None
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
                return None
            key = self.keys.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key.key,
                algorithms=["RS256"],
                issuer=self.issuer,
                audience=self.audience,
                options={"require": ["iss", "sub", "aud", "exp", "iat"]},
            )
        except (jwt.PyJWTError, TypeError, ValueError, OverflowError):
            return None
        subject = claims["sub"]
        return (self.issuer, subject) if isinstance(subject, str) and subject else None


def r2_client(account: str, bucket: str, access: str, secret: str) -> BaseClient:
    if not re.fullmatch("[a-f0-9]{32}", account) or not re.fullmatch(
        "[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket
    ):
        raise ValueError("Invalid R2 account or bucket")
    return get_session().create_client(
        "s3",
        region_name="auto",
        endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
        aws_access_key_id=access,
        aws_secret_access_key=secret,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def r2_signer(account: str, bucket: str, access: str, secret: str) -> Callable[[str, int], str]:
    client = r2_client(account, bucket, access, secret)

    def sign(key: str, seconds: int) -> str:
        return client.generate_presigned_url(
            "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=seconds
        )

    return sign


def configure(app: Flask, env: Mapping[str, str]) -> None:
    def group(*names: str) -> list[str]:
        values = [env.get(name, "").strip() for name in names]
        if any(values) and not all(values):
            raise ValueError("Incomplete provider configuration")
        return values if all(values) else []

    if auth := group("API_ISSUER", "API_AUDIENCE", "API_JWKS_URL"):
        app.extensions["verify_bearer"] = AccessTokens(*auth, ca=env.get("API_JWKS_CA") or None)
    if storage := group(
        "R2_ACCOUNT_ID", "R2_PRIVATE_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"
    ):
        app.extensions["sign_private_get"] = r2_signer(*storage)
