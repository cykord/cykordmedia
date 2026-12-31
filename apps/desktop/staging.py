"""Launch the staging desktop, or exercise it across three independent processes."""

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from account import Account, native_vault
from main import Studio
from PySide6.QtWidgets import QApplication

ORIGIN = "https://cykord-staging-api-8xxux.ondigitalocean.app"
OIDC = "https://cykord-staging-auth-phfya.ondigitalocean.app/realms/cykord-staging/protocol/openid-connect/"


def configure() -> None:
    os.environ.pop("CYKORD_TLS_CERT", None)
    os.environ.update(
        CYKORD_API_ORIGIN=ORIGIN,
        CYKORD_CLIENT_ID="cykord-desktop",
        CYKORD_AUTHORIZE_URL=OIDC + "auth",
        CYKORD_TOKEN_URL=OIDC + "token",
        CYKORD_SCOPE="openid profile",
    )


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def start() -> Studio:
    window = Studio()
    window.setWindowTitle("Cykord Media · Staging")
    window.show()
    window.start()
    return window


def wait(app: QApplication, window: Studio, timeout: int = 20) -> None:
    end = time.monotonic() + timeout
    while window.active or window.task:
        app.processEvents()
        require(window.isVisible() and time.monotonic() < end, "Window closed or check expired.")
        time.sleep(0.01)
    app.processEvents()
    require(window.status.text() == "Connected", "Staging health check failed.")


def exercise(step: str, service: str) -> None:
    def isolated(*args: object) -> Account:
        account = Account(*args)
        account.service = service
        return account

    browser = webbrowser.open

    def prompt(url: str) -> bool:
        require(url.startswith(OIDC + "auth?"), "Unexpected authorization endpoint.")
        return browser(url + "&prompt=login&login_hint=studio-demo")

    app = QApplication([])
    with patch("workers.Account", isolated), patch("account.webbrowser.open", prompt):
        window = start()
        try:
            wait(app, window)
            if step in ("login", "reopen"):
                require(window.account_label.text() == "Signed out", "Expected signed-out window.")
                require(window.next_action == "login", "Expected sign-in button.")
            if step == "login":
                window.account_button.click()
                wait(app, window, 140)
            if step != "reopen":
                require(window.account_label.text() == "Studio Demo", "Demo profile unavailable.")
                require(window.next_action == "logout", "Expected sign-out button.")
            if step == "restore":
                print("Restored Studio Demo in a new desktop process.", flush=True)
                window.account_button.click()
                wait(app, window)
                require(window.account_label.text() == "Signed out", "Sign-out failed.")
                require(window.next_action == "login", "Expected sign-in after logout.")
        finally:
            window.close()
            window.pool.waitForDone(15000)


def check() -> None:
    vault = native_vault()
    suffix = str(uuid4())
    service = "Cykord Media staging check " + suffix
    require(vault.get_password(service, "access") is None, "Test credential already exists.")
    try:
        for step in ("login", "restore", "reopen"):
            subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), step, suffix],
                check=True,
                timeout=190,
            )
            saved = vault.get_password(service, "access")
            if step == "login":
                require(bool(saved), "Missing native credential.")
                print("Studio Demo signed in and saved in native credential storage.", flush=True)
            else:
                require(saved is None, "Unexpected saved credential after logout.")
        response = httpx.get(ORIGIN + "/api/v1/users/me", timeout=8, trust_env=False)
        require(response.status_code == 401, "Expected unauthenticated denial.")
        print(
            "Signed out, verified credential removal and signed-out reopen. Anonymous HTTP 401.",
            UUID(response.headers["X-Request-ID"]),
        )
    finally:
        if vault.get_password(service, "access") is not None:
            vault.delete_password(service, "access")


def main() -> None:
    configure()
    if len(sys.argv) == 1:
        app = QApplication([])
        window = start()
        app.exec()
        window.pool.waitForDone(15000)
    elif sys.argv[1:] == ["--check"]:
        check()
    elif len(sys.argv) == 3 and sys.argv[1] in ("login", "restore", "reopen"):
        exercise(sys.argv[1], "Cykord Media staging check " + str(UUID(sys.argv[2])))
    else:
        sys.exit("Use staging.py or staging.py --check")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Staging desktop stopped ({type(exc).__name__}).")
