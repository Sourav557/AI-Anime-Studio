"""Reliable core editor entry point for distribution testing.

This entry intentionally packages only the Assemble editor and its project/render
dependencies. Optional AI, transcription, and perception components are omitted
from this first build so the Windows executable can be produced reliably.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

from core import telemetry
from core.crash_reporting import exception_report


def _configure_bundled_ffmpeg():
    """Prefer FFmpeg shipped beside a frozen executable over system PATH."""
    if not getattr(sys, "frozen", False):
        return
    base = Path(sys.executable).resolve().parent
    for candidate in (
        base / "ffmpeg", base / "_internal" / "ffmpeg", base, base / "bin"
    ):
        if (candidate / "ffmpeg.exe").exists():
            os.environ["PATH"] = str(candidate) + os.pathsep + os.environ.get(
                "PATH", "")
            return


_configure_bundled_ffmpeg()

from PySide6.QtCore import QLockFile, Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QMainWindow, QMessageBox,
)

from core.project import Project, load_project, save_project
from ui.components.timeline_editor import TimelineEditorView


class AssembleCoreWindow(QMainWindow):
    def __init__(self, project_path: str | None = None):
        super().__init__()
        self.project = Project(name="Untitled")
        self.project_path = None
        self.setWindowTitle("Anime AI Studio — Assemble Core")
        self.resize(1600, 1000)
        self.view = TimelineEditorView(theme="dark")
        self.setCentralWidget(self.view)
        self._build_menu()
        if project_path:
            self.open_project(project_path)

    def _build_menu(self):
        file_menu = self.menuBar().addMenu("File")
        open_action = QAction("Open Project…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.choose_project)
        file_menu.addAction(open_action)
        save_action = QAction("Save Project", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_current)
        file_menu.addAction(save_action)
        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu("Help")
        about_action = QAction("About Assemble Core", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

    def choose_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open project", "", "Anime AI Studio project (*.json)")
        if path:
            self.open_project(path)

    def open_project(self, path: str):
        try:
            self.project = load_project(path)
            self.project_path = os.path.abspath(path)
            self.view.set_project(self.project, self.project_path)
            self.view.timelineApplied.connect(self.save_current)
            self.setWindowTitle(
                f"{self.project.name} — Anime AI Studio Assemble Core")
        except Exception as exc:
            QMessageBox.critical(self, "Open project", str(exc))

    def save_current(self):
        if not self.project_path:
            path, _ = QFileDialog.getSaveFileName(
                self, "Save project", "project.json", "Project (*.json)")
            if not path:
                return
            self.project_path = os.path.abspath(path)
        self.project.segments = self.view.timeline.to_segments()
        save_project(self.project, self.project_path)

    def closeEvent(self, event):
        self.view.shutdown()
        super().closeEvent(event)

    def show_about(self):
        QMessageBox.about(
            self, "Anime AI Studio — Assemble Core",
            "Assemble Core\n\nNative timeline, preview, captions and export.\n"
            "This build intentionally excludes optional AI/transcription "
            "components for reliable packaging.")


def _crash_hook(exc_type, exc_value, exc_tb):
    telemetry.record("crash", exc_type.__name__)
    report = exception_report(exc_type, exc_value, exc_tb)
    trace = "".join(
        traceback.format_exception(exc_type, exc_value, exc_tb))
    QMessageBox.critical(
        None, "Anime AI Studio",
        trace + (f"\n\nCrash report:\n{report}" if report else ""))


def main():
    sys.excepthook = _crash_hook
    app = QApplication(sys.argv)
    lock = QLockFile(
        str(Path(tempfile.gettempdir()) / "anime_ai_studio_core.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(100):
        QMessageBox.warning(
            None, "Anime AI Studio",
            "Another Assemble Core instance is already running.")
        sys.exit(0)
    app.setApplicationName("Anime AI Studio")
    app.setOrganizationName("Anime AI Studio")
    project_path = None
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        project_path = sys.argv[1]
    window = AssembleCoreWindow(project_path)
    window.show()
    telemetry.record("app_start")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
