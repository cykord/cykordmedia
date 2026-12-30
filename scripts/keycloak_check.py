"""Exercise a real local authorization code exchange using only the synthetic user."""

import secrets
import ssl
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from authlib.oauth2.rfc6749.parameters import prepare_grant_uri
from authlib.oauth2.rfc7636 import create_s256_code_challenge

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/desktop"))
from account import Provider, callback_code  # noqa: E402


class Form(HTMLParser):
    action = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        fields = dict(attrs)
        if tag == "form" and fields.get("id") == "kc-form-login":
            self.action = fields.get("action") or ""


def require(ok: bool, step: str) -> None:
    if not ok:
        raise SystemExit(f"Failed local check: {step}")


def main() -> None:
    base = "https://127.0.0.1:8443/realms/cykord-local/"
    provider = Provider.configured()
    if (
        not provider
        or provider.authorize != base + "protocol/openid-connect/auth"
        or (provider.token != base + "protocol/openid-connect/token")
    ):
        raise SystemExit("Only the local Keycloak realm is permitted")
    local = ROOT / ".local/keycloak"
    demo = dict(line.split("=", 1) for line in (local / "demo.env").read_text().splitlines())
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    redirect = "http://127.0.0.1:49177/callback"
    params = dict(redirect_uri=redirect, scope=provider.scope, state=state)
    url = prepare_grant_uri(
        provider.authorize,
        provider.client_id,
        "code",
        **params,
        code_challenge=create_s256_code_challenge(verifier),
        code_challenge_method="S256",
    )
    tls = ssl.create_default_context(cafile=str(local / "tls/localhost.pem"))
    with httpx.Client(verify=tls, trust_env=False, timeout=10) as client:
        no_pkce = prepare_grant_uri(provider.authorize, provider.client_id, "code", **params)
        result = client.get(no_pkce)
        require(
            result.status_code == 400 or "error=" in result.headers.get("location", ""),
            "missing PKCE must fail",
        )
        require(
            client.get(url.replace("%2Fcallback", "%2Fother")).status_code == 400,
            "unregistered redirect must fail",
        )
        form = Form()
        form.feed(client.get(url).text)
        require(form.action.startswith(base + "login-actions/authenticate?"), "trusted login form")
        result = client.post(
            form.action, data={"username": "studio-demo", "password": demo["DEMO_PASSWORD"]}
        )
        location = result.headers.get("location", "")
        require(location.startswith(redirect + "?"), "demo login redirect")
        target = urlsplit(location)
        code = callback_code(target.path + "?" + target.query, state)
        result = client.post(
            provider.token,
            data={
                "grant_type": "authorization_code",
                "client_id": provider.client_id,
                "redirect_uri": redirect,
                "code": code,
                "code_verifier": verifier,
            },
        )
        require(result.status_code == 200, "token exchange")
        tokens = result.json()
        endpoint = "http://127.0.0.1:5187/api/v1/users/me"
        require(client.get(endpoint).status_code == 401, "anonymous rejection")
        for kind, expected in (("id_token", 401), ("access_token", 200)):
            result = client.get(endpoint, headers={"Authorization": "Bearer " + tokens[kind]})
            require(result.status_code == expected, f"{kind} API status {result.status_code}")
        require(result.json()["display_name"] == "Studio Demo", "profile")
        print("Passed PKCE, redirect, real login, ID token and anonymous denial, profile.")


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, ValueError, KeyError):
        raise SystemExit("Local sign-in check failed. Check services and local settings.") from None
