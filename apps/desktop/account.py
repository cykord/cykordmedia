"""Native OAuth public client. Invoke network and vault operations only on workers."""

import os
import secrets
import ssl
import sys
import time
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
from authlib.oauth2.rfc6749.parameters import prepare_grant_uri
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from keyring.backend import KeyringBackend


@dataclass(frozen=True)
class Provider:
    client_id: str
    authorize: str
    token: str
    scope: str

    @classmethod
    def configured(cls) -> "Provider | None":
        values = [
            os.getenv("CYKORD_" + key, "").strip()
            for key in ("CLIENT_ID", "AUTHORIZE_URL", "TOKEN_URL", "SCOPE")
        ]
        if not any(values):
            return None
        if not all(values):
            raise ValueError("Incomplete desktop sign-in settings")
        for endpoint in values[1:3]:
            url = urlsplit(endpoint)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.fragment
                or url.query
            ):
                raise ValueError("Invalid sign-in endpoint")
        return cls(*values)


class WindowsTokenVault:
    """Fit ASCII bearer tokens in one 2560-byte Windows credential.

    Keyring serializes strings as UTF-16LE. Each pair of printable ASCII
    bytes forms one non-null, non-surrogate code unit. Windows supplies
    credential protection. This reversible packing only changes the size.
    """

    def __init__(self, backend: KeyringBackend) -> None:
        self.backend = backend

    @staticmethod
    def _encode(token: str) -> str:
        if (
            not (1 <= len(token) <= 2542 and token.isascii() and token.isprintable())
            or " " in token
        ):
            raise ValueError("Unsupported Windows token size or format")
        if len(token) <= 1280 and not token.startswith("CM1:"):
            return token
        raw = token.encode("ascii") + b" " * (len(token) % 2)
        return f"CM1:{len(token):04d}:" + raw.decode("utf-16-le")

    def set_password(self, service: str, username: str, password: str) -> None:
        self.backend.set_password(service, username, self._encode(password))

    def get_password(self, service: str, username: str) -> str | None:
        value = self.backend.get_password(service, username)
        if value is None or not value.startswith("CM1:"):
            return value
        raw = value[9:].encode("utf-16-le", errors="surrogatepass").removesuffix(b" ")
        if not raw.isascii() or not raw:
            raise ValueError("Invalid Windows credential")
        token = raw.decode("ascii")
        if self._encode(token) != value:
            raise ValueError("Invalid Windows credential")
        return token

    def delete_password(self, service: str, username: str) -> None:
        self.backend.delete_password(service, username)


def native_vault() -> KeyringBackend | WindowsTokenVault:
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring

        return Keyring()
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return WindowsTokenVault(WinVaultKeyring())
    raise RuntimeError("Native credential store unavailable")


def callback_code(path: str, state: str) -> str:
    url = urlsplit(path)
    query = parse_qs(url.query, keep_blank_values=True, max_num_fields=10)
    states, codes = query.get("state", []), query.get("code", [])
    if (
        url.path != "/callback"
        or url.netloc
        or url.scheme
        or url.fragment
        or "error" in query
        or len(states) != 1
        or not secrets.compare_digest(states[0].encode(), state.encode())
        or len(codes) != 1
        or not codes[0]
    ):
        raise ValueError("Sign-in callback rejected")
    return codes[0]


class CallbackTimeout(TimeoutError):
    """The system browser did not return a code in time."""


def authorize(provider: Provider, cancel: Event) -> tuple[str, str, str]:
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    received = []

    class Callback(BaseHTTPRequestHandler):
        timeout = 2

        def log_message(self, *args: object) -> None:
            # Browser requests contain authorization codes.
            return

        def do_GET(self) -> None:
            if self.headers.get("Host") != address:
                self.send_error(400)
                return
            try:
                code = callback_code(self.path, state)
            except ValueError:
                self.send_error(400, "Invalid callback")
                return
            received.append(code)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"Return to Cykord Media to finish signing in.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        address = f"127.0.0.1:{server.server_port}"
        redirect = f"http://{address}/callback"
        url = prepare_grant_uri(
            provider.authorize,
            provider.client_id,
            "code",
            redirect_uri=redirect,
            scope=provider.scope,
            state=state,
            code_challenge=create_s256_code_challenge(verifier),
            code_challenge_method="S256",
        )
        if not webbrowser.open(url):
            raise RuntimeError("Browser unavailable")
        server.timeout = 0.25
        deadline = time.monotonic() + 120
        while not received:
            if cancel.is_set() or time.monotonic() >= deadline:
                raise CallbackTimeout("Sign-in cancelled or expired")
            server.handle_request()
    return received[0], redirect, verifier


class AccessDenied(PermissionError):
    """The API rejected this identity and the saved credential was removed."""


class Account:
    def __init__(
        self, origin: str, provider: Provider, vault: KeyringBackend | WindowsTokenVault
    ) -> None:
        self.origin = origin
        self.provider = provider
        self.vault = vault
        self.service = f"Cykord Media | {origin} | {provider.client_id} | {provider.token}"

    def logout(self) -> None:
        if self.vault.get_password(self.service, "access") is not None:
            self.vault.delete_password(self.service, "access")

    def run(self, action: str, cancel: Event) -> str | None:
        if action == "logout":
            self.logout()
            return None
        certificate = os.getenv("CYKORD_TLS_CERT")
        tls = ssl.create_default_context(cafile=certificate) if certificate else True
        with httpx.Client(timeout=8, trust_env=False, verify=tls) as client:
            if action == "login":
                code, redirect, verifier = authorize(self.provider, cancel)
                if cancel.is_set():
                    return None
                response = client.post(
                    self.provider.token,
                    data={
                        "grant_type": "authorization_code",
                        "client_id": self.provider.client_id,
                        "code": code,
                        "redirect_uri": redirect,
                        "code_verifier": verifier,
                    },
                )
                response.raise_for_status()
                data = response.json()
                if data["token_type"].lower() != "bearer":
                    raise ValueError("Unsupported token")
                token = data["access_token"]
            elif action == "restore":
                token = self.vault.get_password(self.service, "access")
            else:
                raise ValueError("Invalid account operation")
            if not token:
                return None
            response = client.get(
                self.origin + "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
            )
            if response.status_code in (401, 403):
                self.logout()
                raise AccessDenied("Sign-in denied")
            response.raise_for_status()
            profile = response.json()
            UUID(profile["id"])
            name = profile["display_name"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Invalid profile")
            if cancel.is_set():
                return None
            if action == "login":
                self.vault.set_password(self.service, "access", token)
                if cancel.is_set():
                    self.logout()
                    return None
            return name
