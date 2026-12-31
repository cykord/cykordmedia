"""Staging-only entry point. Bind the existing private database at runtime."""

import os
import re
import secrets
import ssl
import tempfile
from pathlib import Path

from sqlalchemy.engine import make_url

ISSUER = "https://cykord-staging-auth-phfya.ondigitalocean.app/realms/cykord-staging"


def configure() -> None:
    url = make_url(os.environ.pop("PG_PRIVATE_URL"))
    if not (
        url.drivername in {"postgres", "postgresql"}
        and url.username == "cykord_app"
        and url.database == "cykord_staging"
        and url.password
        and url.port == 25060
        and re.fullmatch(
            r"private-cykord-staging-pg(?:-[a-z0-9-]+)?(?:\.[a-z0-9-]+)*\.db\.ondigitalocean\.com",
            url.host or "",
        )
    ):
        raise ValueError("Unexpected staging database binding")
    certificate = os.environ.pop("PG_CA_PEM").strip()
    if not certificate.startswith("-----BEGIN CERTIFICATE-----") or "PRIVATE KEY" in certificate:
        raise ValueError("Invalid CA")
    ca = Path(tempfile.mkdtemp()) / "cluster.crt"
    ca.write_text(certificate + "\n", encoding="ascii")
    if not ssl.create_default_context(cafile=str(ca)).cert_store_stats()["x509_ca"]:
        raise ValueError("Missing CA")
    url = url.set(
        drivername="postgresql+psycopg",
        query=dict(
            sslmode="verify-full", sslrootcert=str(ca), connect_timeout="5", gssencmode="disable"
        ),
    )
    os.environ.update(
        APP_ENV="staging",
        RATE_LIMIT_SOURCE="digitalocean",
        SECRET_KEY=secrets.token_urlsafe(48),
        DATABASE_URL=url.render_as_string(hide_password=False),
        API_ISSUER=ISSUER,
        API_AUDIENCE="cykord-api",
        API_JWKS_URL=ISSUER + "/protocol/openid-connect/certs",
    )


try:
    configure()
except Exception:
    raise RuntimeError("Private staging database or certificate binding invalid") from None

from wsgi import application  # noqa: E402, F401

if __name__ == "__main__":
    try:
        with application.extensions["engine"].connect() as conn:
            row = conn.exec_driver_sql(
                "SELECT current_user, current_database(), ssl FROM pg_stat_ssl "
                "WHERE pid = pg_backend_pid()"
            ).one()
            if tuple(row) != ("cykord_app", "cykord_staging", True):
                raise RuntimeError
            conn.exec_driver_sql("SELECT id FROM identity.users LIMIT 0")
        print("Verified staging TLS, runtime identity and users table access.")
    except Exception:
        raise SystemExit("Database check failed. Check trusted sources and binding.") from None
