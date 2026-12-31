"""Exercise the actual staging launcher without opening any network connections."""

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.serialization import Encoding

WEB = Path(__file__).resolve().parents[1]
URL = (
    "postgresql://cykord_app:synthetic@"
    "private-cykord-staging-pg.db.ondigitalocean.com:25060/cykord_staging"
)


@pytest.fixture(scope="module")
def ca() -> str:
    key = ed25519.Ed25519PrivateKey.generate()
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Fixture CA")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, None)
    )
    return cert.public_bytes(Encoding.PEM).decode()


@pytest.fixture(autouse=True)
def isolated_temp(monkeypatch, tmp_path):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setenv("TEMP", str(tmp_path))


def launch(url: str, ca: str, check: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-c", "import staging_api as entry\n" + check],
        cwd=WEB,
        env={**os.environ, "PG_PRIVATE_URL": url, "PG_CA_PEM": ca},
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_staging_binding_and_budget(ca):
    result = launch(
        URL + "?sslmode=disable",
        ca,
        """
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
engine = entry.application.extensions["engine"]
assert engine.pool.size() == 4 and engine.pool._max_overflow == 0
assert engine.url.query["sslmode"] == "verify-full"
assert Path(engine.url.query["sslrootcert"]).is_file()
assert os.environ["RATE_LIMIT_SOURCE"] == "digitalocean"
assert os.environ["API_AUDIENCE"] == "cykord-api"
assert os.environ["API_JWKS_URL"] == entry.ISSUER + "/protocol/openid-connect/certs"
assert "PG_PRIVATE_URL" not in os.environ and "PG_CA_PEM" not in os.environ
""",
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("part", ["cykord_app", "private-", "25060", "/cykord_staging"])
def test_reject_wrong_binding(part, ca):
    result = launch(URL.replace(part, "wrong"), ca)
    assert result.returncode != 0 and "binding invalid" in result.stderr
    assert "synthetic" not in result.stderr


def test_reject_bad_ca():
    result = launch(URL, "-----BEGIN CERTIFICATE-----\ninvalid")
    assert result.returncode != 0 and "binding invalid" in result.stderr
    assert "synthetic" not in result.stderr
