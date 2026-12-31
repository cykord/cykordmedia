"""Generate an isolated Keycloak development realm and private local settings."""

import ipaddress
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / ".local/keycloak"
ISSUER = "https://127.0.0.1:8443/realms/cykord-local"
OIDC = ISSUER + "/protocol/openid-connect"


def certificate() -> None:
    tls = HOME / "tls"
    tls.mkdir()
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "127.0.0.1")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=180))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(key, hashes.SHA256())
    )
    (tls / "localhost.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tls / "localhost.key").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )


def realm(subject: str, password: str) -> dict:
    return {
        "realm": "cykord-local",
        "enabled": True,
        "sslRequired": "all",
        "registrationAllowed": False,
        "bruteForceProtected": True,
        "accessTokenLifespan": 300,
        "clients": [
            {
                "clientId": "cykord-desktop",
                "publicClient": True,
                "protocol": "openid-connect",
                "standardFlowEnabled": True,
                "implicitFlowEnabled": False,
                "directAccessGrantsEnabled": False,
                "serviceAccountsEnabled": False,
                "redirectUris": ["http://127.0.0.1/callback"],
                "attributes": {"pkce.code.challenge.method": "S256"},
                "protocolMappers": [
                    {
                        "name": "Cykord API",
                        "protocol": "openid-connect",
                        "protocolMapper": "oidc-audience-mapper",
                        "config": {
                            "included.custom.audience": "cykord-api",
                            "access.token.claim": "true",
                            "id.token.claim": "false",
                        },
                    }
                ],
            }
        ],
        "users": [
            {
                "id": subject,
                "username": "studio-demo",
                "enabled": True,
                "emailVerified": True,
                "firstName": "Studio",
                "lastName": "Demo",
                "email": "studio-demo@example.invalid",
                "credentials": [{"type": "password", "value": password, "temporary": False}],
            }
        ],
    }


def main() -> None:
    os.umask(0o077)
    if HOME.exists():
        raise SystemExit("Local configuration exists. Reuse it without regenerating credentials.")
    HOME.mkdir(parents=True)
    certificate()
    subject, password = str(uuid4()), secrets.token_hex(24)
    (HOME / "import").mkdir()
    (HOME / "import/cykord-local-realm.json").write_text(json.dumps(realm(subject, password)))
    (HOME / "admin.env").write_text(f"LOCAL_KC_ADMIN_PASSWORD={secrets.token_hex(32)}\n")
    (HOME / "demo.env").write_text(f"DEMO_SUBJECT={subject}\nDEMO_PASSWORD={password}\n")
    (HOME / "web.env").write_text(
        f"API_ISSUER={ISSUER}\nAPI_AUDIENCE=cykord-api\nAPI_JWKS_URL={OIDC}/certs\n"
        "API_JWKS_CA=.local/keycloak/tls/localhost.pem\n"
    )
    (HOME / "desktop.env").write_text(
        f"CYKORD_CLIENT_ID=cykord-desktop\nCYKORD_AUTHORIZE_URL={OIDC}/auth\n"
        f"CYKORD_TOKEN_URL={OIDC}/token\nCYKORD_SCOPE=openid\n"
        "CYKORD_TLS_CERT=.local/keycloak/tls/localhost.pem\n"
    )


if __name__ == "__main__":
    main()
