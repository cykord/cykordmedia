import threading
import time

import api_client
import httpx
import pytest
import workers
from main import Studio
from PySide6.QtWidgets import QApplication


@pytest.mark.parametrize("origin", ["http://example.org", "https://host/path", "https://u@host"])
def test_reject_origin(monkeypatch, origin):
    monkeypatch.setenv("CYKORD_API_ORIGIN", origin)
    with pytest.raises(ValueError):
        api_client.api_origin()


@pytest.mark.parametrize(
    "error,status", [(httpx.ConnectError, "Offline"), (httpx.ReadTimeout, "Timed out")]
)
def test_failures(monkeypatch, error, status):
    def fail(*args, **kwargs):
        raise error("private details")

    monkeypatch.setattr(httpx, "get", fail)
    assert api_client.check_health(api_client.api_origin()) == status


def test_responsive_shell(monkeypatch):
    app = QApplication.instance() or QApplication([])
    started, release = threading.Event(), threading.Event()

    def slow(origin):
        started.set()
        release.wait(2)
        return "Connected"

    monkeypatch.setattr(workers, "check_health", slow)
    window = Studio()
    window.show()
    window.retry.click()
    assert started.wait(1)
    window.menu.setCurrentRow(1)
    app.processEvents()
    assert window.pages.currentIndex() == 1
    window.menu.setCurrentRow(0)
    window.cancel.click()
    release.set()
    assert window.pool.waitForDone(2000)
    app.processEvents()
    assert window.status.text() == "Cancelled"
    window.retry.click()
    deadline = time.monotonic() + 2
    while window.active and time.monotonic() < deadline:
        app.processEvents()
    assert window.status.text() == "Connected"
    window.close()


@pytest.mark.parametrize(
    "error, expected",
    [
        (workers.AccessDenied("expired"), "Sign in"),
        (httpx.ConnectError("offline"), "Retry verification"),
    ],
)
def test_restore_failure_actions(monkeypatch, error, expected):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(workers.Provider, "configured", lambda: object())
    monkeypatch.setattr(workers, "native_vault", lambda: object())

    def failed(*args):
        raise error

    monkeypatch.setattr(workers, "Account", failed)
    window = Studio()
    assert window.pool.waitForDone(2000)
    app.processEvents()
    assert window.account_button.isEnabled()
    assert window.account_button.text() == expected
    assert window.clear_button.isHidden() == (expected == "Sign in")
    window.close()
