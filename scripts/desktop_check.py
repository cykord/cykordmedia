"""Local-only Qt integration check with an isolated, disposable native vault entry."""

import os
import ssl
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
from account import Account, native_vault
from api_client import api_origin
from keycloak_check import ROOT, Form, Provider, require
from main import Studio
from PySide6.QtWidgets import QApplication

BASE = "https://127.0.0.1:8443/realms/cykord-local/"
LOCAL = ROOT / ".local/keycloak"


def submit_demo(url: str) -> None:
    """Drive the real login form over HTTPS without logging passwords or codes."""
    require(url.startswith(BASE + "protocol/openid-connect/auth?"), "local authorization URL")
    redirect = parse_qs(urlsplit(url).query)["redirect_uri"][0]
    target = urlsplit(redirect)
    require(
        target.hostname == "127.0.0.1"
        and target.path == "/callback"
        and redirect == f"http://127.0.0.1:{target.port}/callback",
        "loopback only",
    )
    tls = ssl.create_default_context(cafile=str(LOCAL / "tls/localhost.pem"))
    with httpx.Client(verify=tls, trust_env=False, timeout=8) as client:
        form = Form()
        form.feed(client.get(url).text)
        require(form.action.startswith(BASE + "login-actions/authenticate?"), "trusted form")
        values = dict(line.split("=", 1) for line in (LOCAL / "demo.env").read_text().splitlines())
        result = client.post(
            form.action, data={"username": "studio-demo", "password": values["DEMO_PASSWORD"]}
        )
        location = result.headers.get("location", "")
        require(location.startswith(redirect + "?"), "local callback")
        require(client.get(location).status_code == 200, "callback accepted")


def main() -> None:
    provider = Provider.configured()
    require(
        api_origin() == "http://127.0.0.1:5187"
        and provider is not None
        and provider.authorize == BASE + "protocol/openid-connect/auth"
        and provider.token == BASE + "protocol/openid-connect/token",
        "local configuration",
    )
    app = QApplication([])
    vault = native_vault()
    service = f"Cykord Media QA {uuid4()}"
    require(vault.get_password(service, "access") is None, "isolated keychain")
    windows = []
    pending = []

    def isolated(*args):
        account = Account(*args)
        account.service = service
        return account

    def wait(window, timeout=15):
        deadline = time.monotonic() + timeout
        while window.task or window.active:
            app.processEvents()
            for job in pending:
                if job.done():
                    job.result()
            require(time.monotonic() < deadline, "worker deadline")
            time.sleep(0.01)
        app.processEvents()

    def create():
        window = Studio()
        windows.append(window)
        window.show()
        window.start()
        wait(window)
        require(window.status.text() == "Connected", "API connection")
        return window

    with ThreadPoolExecutor(max_workers=1) as pool, patch("workers.Account", isolated):

        def browser(url):
            pending.append(pool.submit(submit_demo, url))
            return True

        try:
            first = create()
            require(first.next_action == "login", "initial state")
            if os.environ.get("INTERACTIVE_CHECK") == "1":
                open_browser = webbrowser.open

                def prompt(url: str) -> bool:
                    require(url.startswith(BASE + "protocol/openid-connect/auth?"), "local sign-in")
                    return open_browser(url + "&login_hint=studio-demo")

                with patch("account.webbrowser.open", prompt):
                    first.account_button.click()
                    wait(first, 135)
            else:
                with patch("account.webbrowser.open", browser):
                    first.account_button.click()
                    wait(first)
                for job in pending:
                    job.result()
            require(
                first.account_label.text() == "Studio Demo",
                "demo login did not complete. Use studio-demo and a fresh sign-in window",
            )
            require(bool(vault.get_password(service, "access")), "credential saved")
            first.hide()
            second = create()
            require(second.account_label.text() == "Studio Demo", "restored profile")
            second.menu.setCurrentRow(1)
            app.processEvents()
            require(second.pages.currentIndex() == 1, "navigation")
            second.menu.setCurrentRow(0)
            app.processEvents()
            if os.environ.get("CAPTURE_CHECK") == "1":
                second.grab().save(str(LOCAL / "desktop-check.png"))
            second.account_button.click()
            wait(second)
            require(second.next_action == "login", "logout")
            require(vault.get_password(service, "access") is None, "credential deleted")
            second.hide()
            require(create().account_label.text() == "Signed out", "signed out on reopen")
            print("Passed desktop sign-in, native vault save, restore, sign-out and reopen.")
        finally:
            for window in windows:
                window.close()
            if windows:
                windows[0].pool.waitForDone(15000)
            if vault.get_password(service, "access") is not None:
                vault.delete_password(service, "access")


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, KeyError, ValueError):
        raise SystemExit("Desktop check failed. Verify local services and settings.") from None
