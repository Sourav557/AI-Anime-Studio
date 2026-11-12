"""Embedded OpenCut editor surface for the Assemble workspace.

OpenCut is MIT-licensed. This loads a locally hosted OpenCut instance in a
Qt WebEngine view; it never reparents an external application window.
"""
from __future__ import annotations

import os
import subprocess

# QtWebEngine's Chromium sandbox fails to start on this Windows setup.
# OpenCut is loaded only from the local loopback server, never arbitrary web
# content. Revisit this flag before shipping a public build.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")

from PySide6.QtCore import QUrl, Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None


class OpenCutEditor(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.url = os.environ.get("OPENCUT_URL", "http://127.0.0.1:3000/projects")
        self._server_process = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        bar = QHBoxLayout()
        self.lbl_status = QLabel("OpenCut: connecting…")
        self.lbl_status.setObjectName("fieldHint")
        bar.addWidget(self.lbl_status, 1)
        self.btn_reload = QPushButton("Reload")
        self.btn_reload.clicked.connect(self.reload)
        bar.addWidget(self.btn_reload)
        self.btn_start = QPushButton("Start local server")
        self.btn_start.setToolTip(
            "Run OpenCut's local Docker stack from external/opencut.")
        self.btn_start.clicked.connect(self.start_server)
        bar.addWidget(self.btn_start)
        layout.addLayout(bar)

        if QWebEngineView is None:
            fallback = QLabel(
                "Qt WebEngine is not installed. Install PySide6-Addons "
                "to use the embedded OpenCut editor.")
            fallback.setAlignment(Qt.AlignCenter)
            fallback.setWordWrap(True)
            layout.addWidget(fallback, 1)
            return

        self.web = QWebEngineView(self)
        self.web.loadFinished.connect(self._loaded)
        self.web.setUrl(QUrl(self.url))
        layout.addWidget(self.web, 1)

    def _loaded(self, ok):
        if ok:
            self.lbl_status.setText(f"OpenCut: connected — {self.url}")
            self.btn_start.setEnabled(False)
        else:
            self.lbl_status.setText(
                "OpenCut: server offline — start the local server")
            self.btn_start.setEnabled(True)
            # Retry once while a dev server is still compiling its first page.
            from PySide6.QtCore import QTimer
            QTimer.singleShot(3000, self.reload)

    def reload(self):
        if hasattr(self, "web"):
            self.web.reload()

    def start_server(self):
        root = os.path.join(os.getcwd(), "external", "opencut")
        compose = os.path.join(root, "docker-compose.yml")
        if not os.path.exists(compose):
            QMessageBox.warning(
                self, "OpenCut",
                "external/opencut is missing.\n\n"
                "Clone OpenCut into external/opencut first.")
            return
        self.lbl_status.setText("OpenCut: starting local server…")
        self.btn_start.setEnabled(False)
        try:
            # Local development server is the reliable POC path; the Docker
            # production image is currently blocked by upstream build errors.
            subprocess.Popen(
                ["docker", "compose", "up", "-d", "db", "redis",
                 "serverless-redis-http"],
                cwd=root, close_fds=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._server_process = subprocess.Popen(
                ["bun", "dev:web"],
                cwd=root, close_fds=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as exc:
            self.lbl_status.setText(f"OpenCut: failed to start — {exc}")
            self.btn_start.setEnabled(True)
            return
        self.reload()
