import json
from unittest.mock import Mock

import pytest

from scripts import deploy_staging_auth as auth

HOST = "cykord-staging-pg-do-user-123-0.b.db.ondigitalocean.com"


@pytest.fixture(autouse=True)
def synthetic_targets(monkeypatch):
    monkeypatch.setattr(
        auth, "targets", lambda: auth.Targets("project", "net", "auth", "10.88.0.0/20")
    )


def test_tightly_scoped_spec():
    spec = auth.spec("vpc", HOST, "cert", "test-value")
    assert spec["region"] == "nyc" and spec["vpc"] == {"id": "vpc"}
    (service,) = spec["services"]
    assert service["instance_count"] == 1 and service["instance_size_slug"] == "apps-s-1vcpu-2gb"
    assert service["git"] == {"repo_clone_url": auth.REPO, "branch": auth.BRANCH}
    assert "doadmin" not in json.dumps(spec)
    env = {item["key"]: item for item in service["envs"]}
    assert env["PG_PRIVATE_HOST"]["value"] == "private-" + HOST
    assert env["KC_DB_PASSWORD"]["type"] == "SECRET"
    assert all(item["scope"] == "RUN_TIME" for item in env.values())
    assert {rule["match"]["path"]["prefix"] for rule in spec["ingress"]["rules"]} == {
        "/realms/cykord-staging/",
        "/resources/",
    }
    assert all(rule["component"]["preserve_path_prefix"] for rule in spec["ingress"]["rules"])
    assert service["health_check"]["port"] == 9000


def test_wrong_host():
    with pytest.raises(auth.Stop):
        auth.spec("vpc", "production.db.ondigitalocean.com", "cert", "test")


def test_unpublished_branch(monkeypatch):
    monkeypatch.setattr(auth.subprocess, "run", Mock(return_value=Mock(returncode=0, stdout="")))
    with pytest.raises(auth.Stop):
        auth.source()


def test_existing_app_only_monitored(monkeypatch):
    app = {"project_id": "project", "spec": {"name": auth.APP}}
    monkeypatch.setattr(auth.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(auth.os, "environ", {})
    monkeypatch.setattr(auth, "getpass", lambda _: "test")
    monkeypatch.setattr(auth, "source", Mock())
    monkeypatch.setattr(
        auth,
        "items",
        Mock(
            side_effect=[
                [{"id": "project", "name": auth.PROJECT}],
                [
                    {
                        "id": "net",
                        "region": "nyc1",
                        "name": "default-nyc1",
                        "ip_range": "10.88.0.0/20",
                    }
                ],
                [app],
            ]
        ),
    )
    for name in ("monitor", "prepare", "api"):
        monkeypatch.setattr(auth, name, Mock())
    auth.main()
    auth.monitor.assert_called_once_with(app, "test")
    auth.prepare.assert_not_called()
    auth.api.assert_not_called()


def test_monitor_checks_issuer(monkeypatch):
    monkeypatch.setattr(auth, "verify", Mock())
    auth.monitor(
        {
            "default_ingress": "cykord-staging-auth-test.ondigitalocean.app",
            "active_deployment": {"phase": "ACTIVE"},
        },
        "test",
    )
    auth.verify.assert_called_once_with("https://cykord-staging-auth-test.ondigitalocean.app")


def test_https_opener_verifies_public_tls_and_blocks_redirects(monkeypatch):
    import ssl

    handler = Mock()
    monkeypatch.setattr(auth, "HTTPSHandler", handler)
    builder = Mock()
    monkeypatch.setattr(auth, "build_opener", builder)
    auth.https_opener()
    context = handler.call_args.kwargs["context"]
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.cert_store_stats()["x509_ca"] > 0
    builder.assert_called_once_with(auth.NoRedirect, handler.return_value)


@pytest.mark.parametrize("payload", [{"meta": {"total": 0}}, {"apps": None, "meta": {"total": 0}}])
def test_explicit_zero_apps(monkeypatch, payload):
    monkeypatch.setattr(auth, "api", Mock(return_value=payload))
    assert auth.items("apps", "test") == []


@pytest.mark.parametrize(
    "payload",
    [{}, {"meta": {"total": 1}}, {"apps": [], "meta": {"total": 1}}, {"apps": [{"id": "example"}]}],
)
def test_ambiguous_inventory_stops(monkeypatch, payload):
    monkeypatch.setattr(auth, "api", Mock(return_value=payload))
    with pytest.raises(auth.Stop, match="apps"):
        auth.items("apps", "test")


def test_list_summary_and_pagination(monkeypatch):
    responses = [
        {"apps": [{"name": "other"}], "links": {"pages": {"next": "next"}}, "meta": {"total": 2}},
        {"apps": [{"name": auth.APP, "project_id": "project"}], "meta": {"total": 2}},
    ]
    monkeypatch.setattr(auth, "api", Mock(side_effect=responses))
    assert auth.items("apps", "test")[1]["spec"]["name"] == auth.APP


def test_missing_network_field_is_sanitized(monkeypatch):
    monkeypatch.setattr(auth, "api", Mock(return_value={"vpcs": [{"name": "secret-value"}]}))
    with pytest.raises(auth.Stop, match="vpcs.*region") as err:
        auth.items("vpcs", "test")
    assert "secret-value" not in str(err.value)


@pytest.mark.parametrize(
    "resources", [None, [], [{"urn": "do:app:existing"}], [{"urn": "do:dbaas:db"}]]
)
def test_independent_project_check(monkeypatch, resources):
    project = "00000000-0000-0000-0000-000000000001"
    response = {"resources": resources, "meta": {"total": 1}}
    mock = Mock(side_effect=[{"meta": {}}, response])
    monkeypatch.setattr(auth, "api", mock)
    if resources == [{"urn": "do:dbaas:db"}]:
        assert auth.inventory(project, "test") == []
    else:
        with pytest.raises(auth.Stop):
            auth.inventory(project, "test")
    assert mock.call_args.args == (f"projects/{project}/resources?per_page=200", "test")


def test_proposal_has_no_secrets(monkeypatch):
    api = Mock(return_value={"app_cost": 25, "app_name_available": True})
    monkeypatch.setattr(auth, "api", api)
    auth.validate_plan("vpc", "test-token")
    path, _, body = api.call_args.args
    assert path == "apps/propose"
    assert set(body) == {"spec"}
    assert "test-token" not in json.dumps(body)
    assert {e["value"] for e in body["spec"]["services"][0]["envs"] if e["type"] == "SECRET"} == {
        "placeholder"
    }


@pytest.mark.parametrize(
    "reply", [{"app_cost": 26}, {"app_cost": 25, "app_name_available": False}, {}, {"app_cost": 0}]
)
def test_bad_proposal_stops(monkeypatch, reply):
    monkeypatch.setattr(auth, "api", Mock(return_value=reply))
    with pytest.raises(auth.Stop):
        auth.validate_plan("vpc", "test")


def test_create_error_sanitized(monkeypatch):
    from io import BytesIO

    error = auth.HTTPError(
        "https://invalid",
        400,
        "Bad Request",
        {},
        BytesIO(b'{"message":"spec.services[0].envs invalid sensitive-password"}'),
    )
    opener = Mock()
    opener.open.side_effect = error
    monkeypatch.setattr(auth, "https_opener", lambda: opener)
    with pytest.raises(auth.Stop, match="envs") as err:
        auth.api("apps", "token", {"spec": {"envs": [{"value": "sensitive-password"}]}})
    assert "sensitive-password" not in str(err.value)
    assert opener.open.call_count == 1


def test_proposal_rechecks_compatible_fallbacks(monkeypatch):
    api = Mock(
        side_effect=[
            auth.ProposalError("health_check.port must match the service"),
            auth.ProposalError("prefix cannot have a trailing slash"),
            {"app_cost": 25},
        ]
    )
    monkeypatch.setattr(auth, "api", api)
    plan = auth.validate_plan("net", "token")
    probe = plan["services"][0]["health_check"]
    assert "port" not in probe
    assert probe["http_path"] == auth.REALM + "/.well-known/openid-configuration"
    assert [r["match"]["path"]["prefix"] for r in plan["ingress"]["rules"]] == [
        auth.REALM,
        "/resources",
    ]
    assert all(call.args[0] == "apps/propose" for call in api.call_args_list)


def test_unrecognized_validation_failure_stops(monkeypatch):
    api = Mock(side_effect=auth.ProposalError("invalid region"))
    monkeypatch.setattr(auth, "api", api)
    with pytest.raises(auth.Stop, match="invalid region"):
        auth.validate_plan("net", "token")
    assert api.call_count == 1


def test_starter_domain_omits_custom_domain_edge_settings():
    plan = auth.spec("vpc", HOST, "cert", "test-value")
    assert "domains" not in plan
    assert "disable_edge_cache" not in plan
    assert "disable_email_obfuscation" not in plan
    assert "enhanced_threat_control_enabled" not in plan


def test_create_forbidden_names_required_project_scopes(monkeypatch):
    from io import BytesIO

    opener = Mock()
    opener.open.side_effect = auth.HTTPError(
        "https://invalid", 403, "Forbidden", {}, BytesIO(b'{"message":"sensitive-value"}')
    )
    monkeypatch.setattr(auth, "https_opener", lambda: opener)
    with pytest.raises(auth.Stop, match="project:assign_resource") as err:
        auth.api("apps", "test", {"project_id": "project", "spec": {}})
    assert "project:update" in str(err.value)
    assert "sensitive-value" not in str(err.value)
    assert opener.open.call_count == 1


def test_read_forbidden_does_not_request_write_scopes(monkeypatch):
    opener = Mock()
    opener.open.side_effect = auth.HTTPError("https://invalid", 403, "Forbidden", {}, None)
    monkeypatch.setattr(auth, "https_opener", lambda: opener)
    with pytest.raises(auth.HTTPError):
        auth.api("apps", "test")
