import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_hex
from unittest.mock import Mock
from uuid import UUID

import pytest
from app import create_app, rate_limit
from jsonschema import validate

SPEC = json.loads(
    (Path(__file__).resolve().parents[3] / "packages/api_contracts/openapi.json").read_text()
)
ME = "/api/v1/users/me"
HEALTH = "/api/v1/health"
LOGOUT = "/api/v1/auth/logout"


def factory(**settings):
    return create_app(
        {"APP_ENV": "test", "SECRET_KEY": token_hex(), "TEST_DB_PASSWORD": token_hex(), **settings}
    )


@pytest.fixture
def clock(monkeypatch):
    clock = Mock(return_value=10.0)
    monkeypatch.setattr(rate_limit, "time", Mock(monotonic=clock))
    return clock


@pytest.mark.parametrize(
    "path,method,limit,status",
    [(HEALTH, "get", 120, 200), (ME, "get", 60, 401), (LOGOUT, "post", 10, 401)],
)
def test_contract_and_recovery(clock, path, method, limit, status, caplog):
    client = factory().test_client()
    send = getattr(client, method)
    for _ in range(limit):
        assert send(path).status_code == status
    blocked = send(path + "?sensitive=hidden")
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == "60"
    assert blocked.headers["Cache-Control"] == "no-store"
    assert UUID(blocked.headers["X-Request-ID"]).version == 4
    assert blocked.json["error"]["request_id"] == blocked.headers["X-Request-ID"]
    assert blocked.json["error"]["code"] == "http_429"
    assert "hidden" not in caplog.text
    ref = SPEC["paths"][path][method]["responses"]["429"]["$ref"].split("/")[-1]
    schema = SPEC["components"]["responses"][ref]["content"]["application/json"]["schema"]
    validate(blocked.json, schema)
    clock.return_value = 69.9
    assert send(path).headers["Retry-After"] == "1"
    clock.return_value = 70
    assert send(path).status_code == status


def test_separate_clients_routes_apps_and_spoofed_headers(clock):
    app = factory()
    verify = Mock(return_value=None)
    app.extensions["verify_bearer"] = verify
    c = app.test_client()
    for _ in range(60):
        assert c.get(ME).status_code == 401
    headers = {
        "X-Forwarded-For": "192.0.2.1",
        "DO-Connecting-IP": "192.0.2.2",
        "Authorization": "Bearer test",
    }
    assert c.get(ME, headers=headers).status_code == 429
    verify.assert_not_called()
    assert c.head(ME).status_code == 429
    assert c.get(ME, environ_overrides={"REMOTE_ADDR": "::ffff:127.0.0.1"}).status_code == 429
    assert c.get(ME, environ_overrides={"REMOTE_ADDR": "192.0.2.1"}).status_code == 401
    assert c.post(LOGOUT).status_code == 401
    assert c.get(HEALTH).status_code == 200
    assert factory().test_client().get(ME).status_code == 401


def test_ingress_opt_in(clock):
    with pytest.raises(ValueError):
        factory(RATE_LIMIT_SOURCE="unknown")
    c = factory(RATE_LIMIT_SOURCE="digitalocean").test_client()
    for _ in range(10):
        assert c.post(LOGOUT).status_code == 401
    for ip in ["bad", "192.0.2.1, 192.0.2.2", "fe80::1%a"]:
        assert c.post(LOGOUT, headers={"DO-Connecting-IP": ip}).status_code == 429
    assert c.post(LOGOUT, headers={"DO-Connecting-IP": "192.0.2.1"}).status_code == 401


def test_capacity_and_rolling_expiry(clock):
    b = rate_limit.Budget(2, capacity=1)
    assert b.retry_after("a") == 0
    clock.return_value = 20
    assert b.retry_after("a") == 0
    assert b.retry_after("b") == 60
    assert b.retry_after("a") == 50
    clock.return_value = 70
    assert b.retry_after("a") == 0
    assert b.retry_after("a") == 10
    clock.return_value = 130
    assert b.retry_after("b") == 0
    assert len(b.clients) == 1


def test_concurrent_admission(clock):
    b = rate_limit.Budget(10)
    with ThreadPoolExecutor(16) as pool:
        delays = list(pool.map(b.retry_after, ["same"] * 100))
    assert delays.count(0) == 10
    assert delays.count(60) == 90
