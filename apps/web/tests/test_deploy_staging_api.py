from unittest.mock import patch

import pytest
from sqlalchemy.engine import make_url

from scripts import deploy_staging_api as api

HOST = "private-cykord-staging-pg-test.db.ondigitalocean.com"


@pytest.fixture(autouse=True)
def synthetic_targets(monkeypatch):
    monkeypatch.setattr(
        api.do, "targets", lambda: api.do.Targets("project", "net", "auth", "10.88.0.0/20")
    )


def test_private_runtime():
    plan = api.spec(HOST, "p@ss:word/#?", "pem")
    assert "databases" not in plan and plan["vpc"]["id"] == "net"
    (service,) = plan["services"]
    assert service["instance_count"] == 1
    assert service["instance_size_slug"] == "apps-s-1vcpu-1gb-fixed"
    assert service["git"]["branch"] == "deploy/flask-staging"
    assert all(e["type"] == "SECRET" and e["scope"] == "RUN_TIME" for e in service["envs"])
    url = make_url(service["envs"][0]["value"])
    assert (url.host, url.database, url.username, url.password) == (
        HOST,
        "cykord_staging",
        "cykord_app",
        "p@ss:word/#?",
    )


@pytest.mark.parametrize("cost", [True, None, 0, 10.01, "10"])
def test_quote(cost):
    with patch.object(api.do, "api", return_value={"app_cost": cost}), pytest.raises(api.do.Stop):
        api.validate("fake")


@pytest.mark.parametrize("host", [HOST[8:], HOST + ".example.invalid", "private-other"])
def test_wrong_host(host):
    with pytest.raises(api.do.Stop):
        api.spec(host, "placeholder", "pem")


def test_existing_app():
    existing = {"spec": {"name": api.APP}, "project_id": "project"}
    with (
        patch.object(api, "source"),
        patch.object(api.sys.stdin, "isatty", return_value=True),
        patch.object(api, "getpass", return_value="fake"),
        patch.object(api, "inventory", return_value=[existing]),
        patch.object(api, "monitor") as monitor,
        patch.object(api.do, "api") as request,
        patch.dict(api.os.environ),
    ):
        api.main()
        monitor.assert_called_once_with(existing, "fake")
        request.assert_not_called()


def test_missing_team():
    with patch.object(api.do, "inventory", return_value=[]), pytest.raises(api.do.Stop):
        api.inventory("fake")


@pytest.mark.parametrize("record", [{"ip": "10.88.0.4"}, "10.88.0.4/32", "10.88.0.4"])
def test_monitor_private_address(record, capsys):
    app = {
        "project_id": "project",
        "spec": {"name": api.APP},
        "vpc": {"egress_ips": [record, record]},
        "active_deployment": {"phase": "ACTIVE"},
    }
    api.monitor(app, "fake")
    out = capsys.readouterr().out
    assert out.count("10.88.0.4/32") == 1
    assert "API active" in out


@pytest.mark.parametrize(
    "record", [{}, None, {"ip": 123}, {"ip": "10.88.0.0/20"}, "192.0.2.1", "::1"]
)
def test_monitor_rejects_bad_address(record):
    with pytest.raises(api.do.Stop):
        api.do.private_ips({"vpc": {"egress_ips": [record]}})


@pytest.mark.parametrize("vpc", [None, {}, {"egress_ips": None}, {"egress_ips": []}])
def test_wait_for_private_address(vpc):
    assert api.do.private_ips({"vpc": vpc}) == []
