"""Opt-in round trip for a dedicated private R2 test bucket only."""

import argparse
import os
import secrets
import ssl
import time
from collections.abc import Callable, Mapping
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from app.providers import r2_client, r2_signer
from app.storage import PrivateStorage
from botocore.client import BaseClient
from botocore.httpsession import get_cert_path

TTL = 5
SIZE = 256


def fetch(url: str) -> tuple[int, bytes]:
    """Do not follow redirects or expose signed query strings in logs."""
    target = urlsplit(url)
    if target.scheme != "https" or not target.hostname:
        raise ValueError("HTTPS required")
    context = ssl.create_default_context(cafile=get_cert_path(True))
    conn = HTTPSConnection(target.hostname, timeout=10, context=context)
    try:
        conn.request("GET", target.path + ("?" + target.query if target.query else ""))
        response = conn.getresponse()
        return response.status, response.read(SIZE + 1)
    finally:
        conn.close()


def local_settings(path: Path) -> dict[str, str]:
    """Load only the four data fields, without executing shell expressions."""
    if path.is_symlink() or (os.name == "posix" and path.stat().st_mode & 0o077):
        raise ValueError("Use a private file with mode 600")
    settings = {}
    expected = {
        "R2_TEST_ACCOUNT_ID",
        "R2_TEST_BUCKET",
        "R2_TEST_ACCESS_KEY_ID",
        "R2_TEST_SECRET_ACCESS_KEY",
    }
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if key not in expected or key in settings or not sep or not value.strip():
            raise ValueError("Incomplete or invalid test configuration")
        settings[key] = value.strip()
    if settings.keys() != expected:
        raise ValueError("Missing test configuration")
    return settings


def check(
    env: Mapping[str, str],
    confirmed: str,
    read: Callable[[str], tuple[int, bytes]] = fetch,
    wait: Callable[[float], None] = time.sleep,
) -> None:
    if env.get("APP_ENV") != "test" or not confirmed or env.get("R2_TEST_BUCKET") != confirmed:
        raise ValueError("An explicitly confirmed test bucket is required")
    if confirmed == env.get("R2_PRIVATE_BUCKET"):
        raise ValueError("Refusing the application bucket")
    args = (
        env.get("R2_TEST_ACCOUNT_ID", ""),
        confirmed,
        env.get("R2_TEST_ACCESS_KEY_ID", ""),
        env.get("R2_TEST_SECRET_ACCESS_KEY", ""),
    )
    if not all(value.strip() for value in args):
        raise ValueError("Missing dedicated test configuration")
    exercise(confirmed, r2_client(*args), r2_signer(*args), read, wait)


def exercise(
    confirmed: str,
    client: BaseClient,
    sign: Callable[[str, int], str],
    read: Callable[[str], tuple[int, bytes]] = fetch,
    wait: Callable[[float], None] = time.sleep,
) -> None:
    actor, project, version = uuid4(), uuid4(), uuid4()
    storage = PrivateStorage(
        lambda user, item: project if (user, item) == (actor, version) else None,
        sign,
    )
    for user, item in ((uuid4(), version), (actor, uuid4())):
        try:
            storage.download(user, item, TTL)
        except PermissionError:
            continue
        raise RuntimeError("Unauthorized download grant")
    key = f"projects/{project}/versions/{version}"
    body = secrets.token_bytes(SIZE)
    client.put_object(
        Bucket=confirmed,
        Key=key,
        Body=body,
        IfNoneMatch="*",
        ContentType="application/octet-stream",
        CacheControl="no-store",
    )
    try:
        grant = storage.download(actor, version, TTL)
        status, error = read(grant.url.partition("?")[0])
        # R2 also reports a missing Authorization header as InvalidArgument.
        missing_auth = (
            status == 400
            and b"<Code>InvalidArgument</Code>" in error
            and b"<Message>Authorization</Message>" in error
        )
        if status not in (401, 403) and not missing_auth:
            raise RuntimeError("Unsigned access was not denied")
        if read(grant.url) != (200, body):
            raise RuntimeError("Signed retrieval failed")
        wait(TTL + 2)
        if read(grant.url)[0] not in (401, 403):
            raise RuntimeError("Expiration was not enforced")
    finally:
        try:
            client.delete_object(Bucket=confirmed, Key=key)
        except Exception:
            print(f"Cleanup failed. Check the synthetic object {key}.")
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-test-bucket", required=True)
    parser.add_argument("--settings", type=Path, help="Private local test file")
    options = parser.parse_args()
    try:
        env = dict(os.environ)
        if options.settings:
            env.update(local_settings(options.settings))
        check(env, options.confirm_test_bucket)
    except ssl.SSLCertVerificationError:
        raise SystemExit("Cloudflare TLS certificate verification failed.") from None
    except ValueError:
        raise SystemExit(
            "Check APP_ENV=test, file permissions, all four fields and bucket name."
        ) from None
    except Exception:
        raise SystemExit(
            "Storage check failed. Verify test settings, access and cleanup."
        ) from None
    print("Private upload, signed retrieval, expiration and cleanup passed.")
