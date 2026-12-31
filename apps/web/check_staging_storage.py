"""Standalone staging R2 check. Only accepts credentials at hidden Terminal prompts."""

import argparse
import re
import sys
import warnings
from getpass import GetPassWarning, getpass
from hashlib import sha256

from app.providers import r2_client, r2_signer
from check_storage import exercise

BUCKET_PIN = "2673c401d541fa02d028ccac61bb59b12c2db984f7586deae0f0f8f592bb4885"


def check(account: str, bucket: str, reader: tuple[str, str], writer: tuple[str, str]) -> None:
    if (
        not re.fullmatch("[a-f0-9]{32}", account)
        or sha256(bucket.encode()).hexdigest() != BUCKET_PIN
    ):
        raise ValueError("Invalid staging target")
    if reader[0] == writer[0] or reader[1] == writer[1] or not all(reader + writer):
        raise ValueError("Distinct credentials required")
    write_client = r2_client(account, bucket, *writer)
    sign = r2_signer(account, bucket, *reader)

    def empty() -> None:
        listing = write_client.list_objects_v2(Bucket=bucket, MaxKeys=1)
        if listing.get("KeyCount") != 0 or listing.get("Contents") or listing.get("IsTruncated"):
            raise RuntimeError("Bucket not empty")

    empty()
    exercise(bucket, write_client, sign)
    empty()


def credentials(role: str) -> tuple[str, str]:
    access = getpass(f"{role} Access Key ID (hidden): ").strip()
    secret = getpass(f"{role} Secret Access Key (hidden): ").strip()
    return access, secret


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--bucket", required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        sys.exit("Interactive Terminal required.")
    warnings.simplefilter("error", GetPassWarning)
    try:
        check(args.account, args.bucket, credentials("Read-only"), credentials("Writer"))
    except Exception as exc:
        sys.exit(f"Staging probe stopped ({type(exc).__name__}). Inspect bucket before retrying.")
    print("Staging R2 passed. Denied wrong actor, wrong object and unsigned access.")
    print("Verified signed 256-byte read, expiry, cleanup and empty bucket.")
