from unittest.mock import Mock
from uuid import uuid4

import pytest
import staging
from account import Provider
from api_client import api_origin


def test_staging_endpoints(monkeypatch):
    for key in ("API_ORIGIN", "CLIENT_ID", "TOKEN_URL", "AUTHORIZE_URL", "SCOPE", "TLS_CERT"):
        monkeypatch.setenv("CYKORD_" + key, "local")
    staging.configure()
    assert api_origin() == staging.ORIGIN
    assert Provider.configured() == Provider(
        "cykord-desktop", staging.OIDC + "auth", staging.OIDC + "token", "openid profile"
    )
    assert "CYKORD_TLS_CERT" not in staging.os.environ


@pytest.mark.parametrize("failure", [False, True])
def test_disposable_credential(monkeypatch, failure):
    vault = Mock()
    vault.get_password.side_effect = (
        [None, "trial", "trial"] if failure else [None, "trial", None, None, None]
    )
    monkeypatch.setattr(staging, "native_vault", lambda: vault)
    steps = []

    def run(command, **kwargs):
        steps.append(command[-2])
        if failure and command[-2] == "restore":
            raise TimeoutError

    monkeypatch.setattr(staging.subprocess, "run", run)
    get = Mock(return_value=Mock(status_code=401, headers={"X-Request-ID": str(uuid4())}))
    monkeypatch.setattr(staging.httpx, "get", get)
    if failure:
        with pytest.raises(TimeoutError):
            staging.check()
        vault.delete_password.assert_called_once_with(
            vault.get_password.call_args.args[0], "access"
        )
        get.assert_not_called()
    else:
        staging.check()
        assert steps == ["login", "restore", "reopen"]
        vault.delete_password.assert_not_called()
        get.assert_called_once_with(staging.ORIGIN + "/api/v1/users/me", timeout=8, trust_env=False)
    assert vault.get_password.call_args.args[0].startswith("Cykord Media staging check ")
