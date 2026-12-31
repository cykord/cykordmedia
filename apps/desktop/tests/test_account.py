import secrets
from threading import Event, Thread
from unittest.mock import Mock
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

import account
import httpx
import pytest
from account import Account, Provider, authorize, callback_code
from authlib.oauth2.rfc7636 import create_s256_code_challenge

PROVIDER = Provider(
    "studio", "https://issuer.invalid/authorize", "https://issuer.invalid/token", "api"
)


@pytest.mark.parametrize(
    "path",
    [
        "/callback?code=x",
        "/callback?state=wrong&code=x",
        "/callback?state=s&code=x&code=y",
        "/callback?state=s&state=s&code=x",
        "/callback?state=s&code=x&error=denied",
        "/elsewhere?state=s&code=x",
    ],
)
def test_invalid_callbacks(path):
    with pytest.raises(ValueError):
        callback_code(path, "s")


def test_loopback(monkeypatch):
    query = {}
    threads = []
    statuses = []

    def simulated_browser(url):
        query.update(parse_qs(urlsplit(url).query))

        def submit():
            with httpx.Client(trust_env=False, timeout=3) as client:
                for state in ("wrong", query["state"][0]):
                    target = (
                        query["redirect_uri"][0] + "?" + urlencode({"state": state, "code": "ok"})
                    )
                    statuses.append(client.get(target).status_code)

        threads.append(Thread(target=submit))
        threads[0].start()
        return True

    monkeypatch.setattr(account.webbrowser, "open", simulated_browser)
    code, redirect, verifier = authorize(PROVIDER, Event())
    threads[0].join(5)
    assert statuses == [400, 200]
    assert code == "ok" and redirect.startswith("http://127.0.0.1:")
    assert query["code_challenge"] == [create_s256_code_challenge(verifier)]
    assert query["code_challenge_method"] == ["S256"]


def test_login_restore_logout(monkeypatch):
    vault = Mock()
    session = Account("https://api.invalid", PROVIDER, vault)
    token = secrets.token_urlsafe(40)
    requests = []

    def send(request):
        requests.append(request)
        if request.url.path == "/token":
            form = parse_qs(request.content.decode())
            assert form["code_verifier"] == ["verifier"] and "client_secret" not in form
            return httpx.Response(200, json={"token_type": "Bearer", "access_token": token})
        assert request.headers["Authorization"] == f"Bearer {token}"
        return httpx.Response(200, json={"id": str(uuid4()), "display_name": "Studio"})

    client = httpx.Client
    monkeypatch.setattr(
        account.httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(send), **kw)
    )
    monkeypatch.setattr(
        account, "authorize", lambda *args: ("code", "http://127.0.0.1/callback", "verifier")
    )
    assert session.run("login", Event()) == "Studio"
    vault.set_password.assert_called_once_with(session.service, "access", token)
    vault.get_password.return_value = token
    assert session.run("restore", Event()) == "Studio"
    session.run("logout", Event())
    vault.delete_password.assert_called_once_with(session.service, "access")
    vault.get_password.return_value = None
    assert session.run("restore", Event()) is None
    assert len(requests) == 3


def test_cancelled_before_exchange(monkeypatch):
    cancel = Event()
    cancel.set()
    monkeypatch.setattr(account, "authorize", lambda *args: ("code", "url", "verifier"))
    vault = Mock()
    assert Account("https://api.invalid", PROVIDER, vault).run("login", cancel) is None
    vault.set_password.assert_not_called()


@pytest.mark.parametrize("status", [401, 403])
def test_invalid_restore_forgets_credentials(monkeypatch, status):
    vault = Mock()
    vault.get_password.return_value = secrets.token_hex()
    session = Account("https://api.invalid", PROVIDER, vault)
    client = httpx.Client
    monkeypatch.setattr(
        account.httpx,
        "Client",
        lambda **kw: client(
            transport=httpx.MockTransport(lambda request: httpx.Response(status)), **kw
        ),
    )
    with pytest.raises(account.AccessDenied):
        session.run("restore", Event())
    vault.delete_password.assert_called_once_with(session.service, "access")


@pytest.mark.parametrize("size", [1, 1280, 1281, 1450, 1490, 1491, 2542])
def test_windows_token_roundtrip(size):
    store = Mock()
    token = secrets.token_urlsafe(size)[:size]
    account.WindowsTokenVault(store).set_password("trial", "access", token)
    service, user, value = store.set_password.call_args.args
    assert (service, user) == ("trial", "access")
    blob = value.encode("utf-16-le")
    assert len(blob) <= 2560 and "\0" not in value
    store.get_password.return_value = blob.decode("utf-16-le")
    reopened = account.WindowsTokenVault(store)
    assert reopened.get_password("trial", "access") == token
    reopened.delete_password("trial", "access")
    store.delete_password.assert_called_once_with("trial", "access")


@pytest.mark.parametrize("token", ["x" * 2543, "x\0", "x\n", "é", ""])
def test_windows_reject_before_write(token):
    store = Mock()
    with pytest.raises(ValueError):
        account.WindowsTokenVault(store).set_password("trial", "access", token)
    store.set_password.assert_not_called()


def test_windows_legacy_and_damaged_entry():
    store = Mock()
    vault = account.WindowsTokenVault(store)
    store.get_password.side_effect = [None, "legacy.jwt.token", "CM1:1490:short"]
    assert vault.get_password("trial", "access") is None
    assert vault.get_password("trial", "access") == "legacy.jwt.token"
    with pytest.raises(ValueError):
        vault.get_password("trial", "access")
