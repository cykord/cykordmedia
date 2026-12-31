import json
from pathlib import Path
from secrets import token_hex
from uuid import UUID

import pytest
from app import create_app
from jsonschema import validate

SPEC = json.loads(
    (Path(__file__).resolve().parents[3] / "packages/api_contracts/openapi.json").read_text()
)
HEALTH = "/api/v1/health"


def config() -> dict[str, str]:
    return {"APP_ENV": "test", "SECRET_KEY": token_hex(32), "TEST_DB_PASSWORD": token_hex()}


def test_health_without_database(monkeypatch, caplog):
    first, second = create_app(config()), create_app(config())
    assert first.secret_key != second.secret_key
    assert first.extensions["engine"] is not second.extensions["engine"]
    monkeypatch.setattr(first.extensions["engine"], "connect", lambda: pytest.fail("DB accessed"))
    client = first.test_client()
    response = client.get(HEALTH + "?private=value")
    assert response.status_code == 200
    assert UUID(response.headers["X-Request-ID"]).version == 4
    assert response.headers["X-Request-ID"] != client.get(HEALTH).headers["X-Request-ID"]
    assert response.headers["X-Request-ID"] in caplog.text
    assert "private" not in caplog.text
    contract = SPEC["paths"][HEALTH]["get"]["responses"]["200"]
    validate(response.json, contract["content"]["application/json"]["schema"])


@pytest.mark.parametrize(
    "method,path,status", [("GET", "/private", 404), ("POST", HEALTH, 405), ("GET", "/crash", 500)]
)
def test_errors(method, path, status, caplog):
    app = create_app(config())

    @app.get("/crash")
    def crash():
        raise RuntimeError("sensitive")

    response = app.test_client().open(path, method=method)
    assert response.status_code == status
    assert response.json["error"]["request_id"] == response.headers["X-Request-ID"]
    assert "sensitive" not in response.text + caplog.text
    if status == 405:
        assert "GET" in response.headers["Allow"]
    contract = SPEC["components"]["responses"]["Error"]
    validate(response.json, contract["content"]["application/json"]["schema"])


@pytest.mark.parametrize(
    "changes",
    [
        {"APP_ENV": "production"},
        {"SECRET_KEY": ""},
        {"APP_ENV": "unknown"},
        {"DATABASE_URL": "postgresql://shared/production"},
        {"APP_ENV": "staging", "DATABASE_URL": "postgresql://server/db?sslmode=disable"},
        {"APP_ENV": "production", "DATABASE_URL": "invalid-sensitive-value"},
    ],
)
def test_invalid_config(changes):
    with pytest.raises(ValueError) as failure:
        create_app(config() | changes)
    assert "sensitive" not in str(failure.value)


def test_contract_paths_match_factory():
    app = create_app(config())
    routes = {
        (rule.rule, method.lower())
        for rule in app.url_map.iter_rules()
        for method in rule.methods - {"OPTIONS", "HEAD"}
    }
    assert routes == {
        (path, method) for path, methods in SPEC["paths"].items() for method in methods
    }


def test_local_database_ports():
    from app.config import database_url

    env = config() | {"DEV_DB_PASSWORD": token_hex()}
    assert database_url(env).port == 55433
    assert database_url(env | {"APP_ENV": "development"}).port == 55432
    ports = {"DEV_DB_PORT": "56432", "TEST_DB_PORT": "56433"}
    for profile, expected in [("development", 56432), ("test", 56433)]:
        url = database_url(env | ports | {"APP_ENV": profile})
        assert url.port == expected and url.host == "127.0.0.1"


@pytest.mark.parametrize("value", ["", "0", "65536", "55432", "-1", "remote:5432"])
def test_reject_unsafe_test_port(value):
    with pytest.raises(ValueError):
        create_app(config() | {"TEST_DB_PORT": value})
