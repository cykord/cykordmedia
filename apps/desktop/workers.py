from threading import Event

from account import AccessDenied, Account, CallbackTimeout, Provider, native_vault
from api_client import check_health
from PySide6.QtCore import QObject, QRunnable, Signal


class Result(QObject):
    ready = Signal(str)


class HealthCheck(QRunnable):
    def __init__(self, origin: str) -> None:
        super().__init__()
        self.origin = origin
        self.cancelled = Event()
        self.result = Result()

    def run(self) -> None:
        if not self.cancelled.is_set():
            try:
                status = check_health(self.origin)
            except Exception:
                status = "Connection check failed"
            if not self.cancelled.is_set():
                self.result.ready.emit(status)


class AccountResult(QObject):
    ready = Signal(str, str)


class AccountTask(QRunnable):
    def __init__(self, origin: str, provider: Provider, action: str) -> None:
        super().__init__()
        self.origin = origin
        self.provider = provider
        self.action = action
        self.cancelled = Event()
        self.result = AccountResult()

    def run(self) -> None:
        try:
            user = Account(self.origin, self.provider, native_vault()).run(
                self.action, self.cancelled
            )
        except CallbackTimeout:
            if self.cancelled.is_set():
                self.result.ready.emit("Sign-in cancelled.", "login")
            else:
                self.result.ready.emit("Sign-in timed out. Open a new sign-in window.", "login")
        except AccessDenied:
            self.result.ready.emit("Access denied or expired. Sign in again.", "login")
        except Exception:
            if self.action == "logout":
                self.result.ready.emit("Could not clear saved sign-in.", "logout")
            elif self.action == "restore":
                self.result.ready.emit("Could not verify saved sign-in.", "restore")
            else:
                self.result.ready.emit("Sign-in cancelled or unsuccessful.", "login")
        else:
            self.result.ready.emit(user or "Signed out", "logout" if user else "login")
