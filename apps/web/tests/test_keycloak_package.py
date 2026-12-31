"""Staging build invariants independent of Docker and live identity data."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "deploy" / "keycloak"


def test_minimal_staging_realm():
    realm = json.loads((ROOT / "cykord-staging-realm.json").read_text())
    assert realm["realm"] == "cykord-staging" and realm["enabled"]
    assert realm["sslRequired"] == "all" and realm["bruteForceProtected"]
    assert not realm.get("users") and not realm.get("identityProviders")
    for flag in ("registrationAllowed", "resetPasswordAllowed", "rememberMe"):
        assert realm[flag] is False
    assert realm["accessTokenLifespan"] == 300
    (client,) = realm["clients"]
    assert client["clientId"] == "cykord-desktop"
    assert client["standardFlowEnabled"] and client["publicClient"]
    assert "secret" not in client
    for flag in ("implicitFlowEnabled", "directAccessGrantsEnabled", "serviceAccountsEnabled"):
        assert client[flag] is False
    assert client["attributes"]["pkce.code.challenge.method"] == "S256"
    assert client["redirectUris"] == ["http://127.0.0.1/callback"]
    (mapper,) = client["protocolMappers"]
    assert mapper["protocolMapper"] == "oidc-audience-mapper"
    assert mapper["config"] == {
        "included.custom.audience": "cykord-api",
        "access.token.claim": "true",
        "id.token.claim": "false",
    }


def test_staging_build_boundaries():
    assert (ROOT / ".dockerignore").read_text().splitlines() == [
        "**",
        "!start.sh",
        "!cykord-staging-realm.json",
    ]
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert dockerfile.startswith("FROM quay.io/keycloak/keycloak:26.8.4@sha256:")
    assert "KC_DB_POOL_MAX_SIZE=5" in dockerfile
    assert "KC_HOSTNAME_STRICT=true" in dockerfile
    assert "KC_DB_USERNAME=keycloak_app" in dockerfile
    assert "KC_DB_SCHEMA=keycloak" in dockerfile
    assert "KC_BOOTSTRAP_ADMIN" not in dockerfile
    launcher = (ROOT / "start.sh").read_text()
    assert "keycloak_staging?sslmode=verify-full&sslrootcert=/tmp/cluster.crt" in launcher
    assert "start --optimized --import-realm" in launcher
