import sys
from pathlib import Path

from account import Provider
from api_client import api_origin
from PySide6.QtCore import Qt, QThreadPool, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from workers import AccountTask, HealthCheck


class Studio(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Cykord Media")
        self.resize(850, 500)
        self.origin = api_origin()
        self.active: HealthCheck | None = None
        self.pool = QThreadPool.globalInstance()
        self.setStyleSheet(Path(__file__).with_name("studio.qss").read_text())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        sidebar = QWidget(objectName="sidebar")
        sidebar.setFixedWidth(205)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(18, 32, 18, 24)
        nav.addWidget(QLabel("CYKORD  /  MEDIA", objectName="brand"))
        self.menu = QListWidget()
        self.menu.addItems(["Overview", "Connection"])
        nav.addWidget(self.menu)
        nav.addWidget(QLabel("STUDIO    /    01"))
        layout.addWidget(sidebar)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages)
        self.status = QLabel("Not checked", objectName="status")
        self.retry = QPushButton("Check connection")
        self.cancel = QPushButton("Cancel")
        self.cancel.setEnabled(False)
        self.retry.clicked.connect(self.start)
        self.cancel.clicked.connect(self.stop)
        overview = self.page("Studio overview", "API CONNECTION")
        overview.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addWidget(self.retry)
        actions.addWidget(self.cancel)
        actions.addStretch()
        overview.addLayout(actions)
        overview.addStretch()
        self.task: AccountTask | None = None
        self.next_action = "login"
        self.account_label = QLabel("Sign-in is not configured")
        self.account_label.setTextFormat(Qt.TextFormat.PlainText)
        self.account_button = QPushButton("Sign in")
        self.account_button.clicked.connect(self.account_clicked)
        overview.addWidget(self.account_label)
        self.clear_button = QPushButton("Sign out locally")
        self.clear_button.clicked.connect(lambda: self.begin_account("logout"))
        self.clear_button.hide()
        account_actions = QHBoxLayout()
        account_actions.addWidget(self.account_button)
        account_actions.addWidget(self.clear_button)
        overview.addLayout(account_actions)
        self.provider = Provider.configured()
        self.account_button.setVisible(self.provider is not None)
        if self.provider:
            self.begin_account("restore")
        details = self.page("Connection", "SERVER")
        details.addWidget(QLabel(self.origin))
        details.addWidget(QLabel("GET /api/v1/health"))
        details.addWidget(QLabel("This check confirms that the API responds."))
        details.addStretch()
        self.menu.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.menu.setCurrentRow(0)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.stop()
        if self.task:
            self.task.cancelled.set()
        super().closeEvent(event)

    @Slot()
    def account_clicked(self) -> None:
        if self.task:
            self.task.cancelled.set()
            self.account_button.setEnabled(False)
            return
        self.begin_account(self.next_action)

    def begin_account(self, action: str) -> None:
        if not self.provider or self.task:
            return
        self.clear_button.hide()
        self.task = AccountTask(self.origin, self.provider, action)
        self.task.result.ready.connect(self.account_finished)
        self.account_button.setEnabled(action == "login")
        self.account_button.setText("Cancel sign-in" if action == "login" else "Please wait")
        self.account_label.setText(
            "Continue in your browser" if action == "login" else "Checking account…"
        )
        self.pool.start(self.task)

    @Slot(str, str)
    def account_finished(self, message: str, next_action: str) -> None:
        self.task = None
        self.next_action = next_action
        self.account_label.setText(message)
        self.account_button.setText(
            {"login": "Sign in", "logout": "Sign out", "restore": "Retry verification"}[next_action]
        )
        self.account_button.setEnabled(True)
        self.clear_button.setVisible(next_action == "restore")

    def page(self, title: str, section: str) -> QVBoxLayout:
        page = QWidget()
        self.pages.addWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(42, 32, 42, 32)
        layout.setSpacing(18)
        layout.addWidget(QLabel(title, objectName="title"))
        layout.addSpacing(32)
        layout.addWidget(QLabel(section, objectName="section"))
        return layout

    @Slot()
    def start(self) -> None:
        if self.active:
            return
        self.active = HealthCheck(self.origin)
        self.active.result.ready.connect(self.finished)
        self.retry.setEnabled(False)
        self.cancel.setEnabled(True)
        self.status.setText("Checking…")
        self.pool.start(self.active)

    @Slot(str)
    def finished(self, status: str) -> None:
        if self.active and self.sender() == self.active.result:
            self.show_result(status)

    def show_result(self, status: str) -> None:
        self.active = None
        self.status.setText(status)
        self.retry.setText("Check again" if status == "Connected" else "Retry")
        self.retry.setEnabled(True)
        self.cancel.setEnabled(False)

    @Slot()
    def stop(self) -> None:
        if self.active:
            self.active.cancelled.set()
            self.show_result("Cancelled")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Studio()
    window.show()
    window.start()
    sys.exit(app.exec())
