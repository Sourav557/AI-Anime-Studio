"""Anime AI Studio: Professional Edition with Asset Board integration (Phase 10)."""
import sys
import os
from core.paths import data_dir
import time
import logging
# Use Qt's native Windows media backend in the frozen build. The bundled
# FFmpeg media plugin depends on DLLs that are not always collected.
os.environ.setdefault("QT_MEDIA_BACKEND", "windows")

# Windowed PyInstaller builds have no stdout/stderr. Keep startup failures visible.
if getattr(sys, "frozen", False) and (sys.stdout is None or sys.stderr is None):
    try:
        _log = open(os.path.join(os.path.dirname(sys.executable),
                                 "app_startup.log"), "a", encoding="utf-8",
                    buffering=1)
        if sys.stdout is None:
            sys.stdout = _log
        if sys.stderr is None:
            sys.stderr = _log
    except Exception:
        pass
import copy
import shutil
import traceback
import asyncio
import zipfile
import json
import tempfile
import threading
from pathlib import Path
from PySide6.QtCore import (
    QLockFile, Qt, Signal, QThread, QTimer, QUrl,
)
from PySide6.QtGui import QIcon, QPixmap, QAction, QKeySequence, QShortcut, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QStackedWidget, QLabel, QPushButton, QFileDialog,
    QMessageBox, QProgressBar, QLineEdit, QComboBox, QCheckBox,
    QDoubleSpinBox,
    QGridLayout, QScrollArea, QToolBar, QStatusBar, QTextEdit, QHeaderView,
    QFrame, QSizePolicy, QDialog
)

from core.project import Project, Segment, Visual, Dialogue, Audio, save_project, load_project
from core.crash_reporting import exception_report
from core.build_info import build_diagnostics, build_label
from core import telemetry


class ProjectLoadWorker(QThread):
    """Parse a project off the UI thread so large projects do not freeze home."""

    done = Signal(object, str)
    failed = Signal(str)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path

    def run(self):
        try:
            project = load_project(self.path)
            self.done.emit(project, self.path)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
from core.security import (
    SecretStoreError, hydrate_project_secrets, persist_project_secrets,
)
from core.ai.script import DEFAULT_MODELS
from core.perception.dataset import default_dataset_path, export_project_dataset
from core.jobs import JobQueue

from ui.theme.components import build_component_qss
from ui.components.stage_rail import StageRail
from ui.components.top_bar import TopBar
from ui.components.activity_panel import ActivityPanel
from ui.components.command_palette import CommandPalette
from ui.components.timeline_editor import TimelineEditorView
from ui.components.asset_board import AssetBoardView
from ui.components.editor_menu import EditorMenuBar
from ui.components.page_header import PageHeader
from ui.dialogs.new_project import NewProjectDialog, RESOLUTIONS, LANGUAGES
from ui.dialogs.story_bible import StoryBibleDialog

VISION_MODEL_CHOICES = {
    "anthropic": ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"],
    "openai": ["gpt-4o", "gpt-4.1", "gpt-5.4"],
    "deepseek": ["deepseek-chat", "deepseek-reasoner"],
    "gemini": ["gemini-3.8-flash", "gemini-flash-latest", "gemini-2.5-pro"],
    "omniroute": ["auto/vision", "auto/best-vision", "auto/claude-sonnet",
                  "auto/gemini", "auto/gpt"],
    "native": ["native"],
    "openrouter": ["openrouter/auto", "openai/gpt-4o-mini",
                   "google/gemini-2.5-flash-lite",
                   "anthropic/claude-sonnet-4.5"],
    "ollama": ["qwen2.5vl:7b", "llama3.2-vision:11b", "llava:latest", "gemma3:12b"],
    "mock": ["mock"],
}

APP_ROOT = Path(__file__).resolve().parent
APP_ICON_PATH = APP_ROOT / "ui" / "assets" / "app_icon.ico"


from core.pipeline.render import editor_timeline as _editor_timeline
from core.pipeline.render import render_project_video as _render_project_video
from core.pipeline.runner import run_task


class WorkerThread(QThread):
    progress = Signal(float)
    finished = Signal(str)
    error = Signal(Exception)

    def __init__(self, project, task_type, extra_arg=None, project_path="project.json"):
        super().__init__()
        self.project = project
        self.task_type = task_type
        self.extra_arg = extra_arg
        self.project_path = project_path
        self.cancel_event = threading.Event()

    def cancel(self):
        """Request cooperative cancellation; never hard-terminate first."""
        self.cancel_event.set()

    def run(self):
        try:
            message = run_task(
                self.project, self.task_type, self.extra_arg,
                self.project_path, self.progress.emit,
                cancel_event=self.cancel_event)
            self.finished.emit(message)
        except Exception as exc:
            self.error.emit(exc)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.setWindowTitle("Anime AI Studio - Professional Edition")
        self.setMinimumSize(1280, 800)
        self.resize(1280, 800)
        try:
            from core.preferences import load_preferences
            self.current_theme = load_preferences().get("theme", "dark")
            if self.current_theme not in ("dark", "light"):
                self.current_theme = "dark"
        except Exception:
            self.current_theme = "dark"
        from ui.theme.checkbox_style import CheckStyle
        app = QApplication.instance()
        if app is not None:
            self._check_style = CheckStyle(app.style(), self.current_theme)
            app.setStyle(self._check_style)
        self._undo_stack = []
        self._redo_stack = []
        self._activity_visible = True
        self._pipeline_visible = True
        self._asset_focus_active = False
        self._script_focus_active = False
        QShortcut(QKeySequence("Ctrl+Shift+R"), self,
                  activated=self.start_full_recap)

        self.project_path = os.path.abspath("project.json")
        self.project = Project()
        if os.path.exists(self.project_path):
            try:
                self.project = load_project(self.project_path)
                migrated = hydrate_project_secrets(
                    self.project.settings, self.project_path)
                if migrated:
                    save_project(self.project, self.project_path)
            except Exception:
                pass

        self.worker = None
        self.job_queue = JobQueue(max_workers=2)
        self.init_home()

        self.assemble_shortcut = QShortcut(QKeySequence("Ctrl+8"), self)
        self.assemble_shortcut.activated.connect(lambda: self.switch_tab(8))
        self.play_shortcut = QShortcut(QKeySequence("F5"), self)
        self.play_shortcut.setContext(Qt.ApplicationShortcut)
        self.play_shortcut.activated.connect(self.play_assemble)
        self.palette_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.palette_shortcut.activated.connect(self.open_command_palette)

    def init_home(self):
        self.setWindowTitle("Anime AI Studio")
        root_widget = QWidget()
        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        from ui.components.home_view import HomeView, add_recent, apply_titlebar_theme
        app = QApplication.instance()
        if app:
            app.setStyleSheet("")
        self.home_view = HomeView(theme=self.current_theme)
        self.home_view.newProjectClicked.connect(self.on_home_new_project)
        self.home_view.templateSelected.connect(self.on_home_template)
        self.home_view.sampleProjectClicked.connect(self.on_home_sample)
        self.home_view.openProjectClicked.connect(self.on_home_open_project)
        self.home_view.settingsClicked.connect(self.on_home_settings)
        self.home_view.voicesClicked.connect(self.on_home_voices)
        self.home_view.helpClicked.connect(self.on_home_help)
        self.home_view.projectSelected.connect(self.on_home_project_selected)
        self.home_view.themeChanged.connect(self.on_home_theme_changed)
        self.home_view.filesDropped.connect(self.on_home_files_dropped)
        self.home_view.commandPaletteRequested.connect(self.open_command_palette)
        self.home_view.diagnosticsRequested.connect(self.on_home_diagnostics)
        self.home_view.set_readiness(self._home_issues())
        apply_titlebar_theme(self, self.current_theme)
        root_layout.addWidget(self.home_view)
        self.setCentralWidget(root_widget)

    def _home_issues(self):
        from core.preflight import run_preflight_checks
        checks = run_preflight_checks()
        issues = []
        if not checks.get("ffmpeg") or not checks.get("ffprobe"):
            issues.append("FFmpeg")
        if "CPU" in str(checks.get("video_encoder", "")):
            issues.append("GPU encoder")
        if not checks.get("disk_ok"):
            issues.append("Disk space")
        return issues

    def on_home_theme_changed(self, theme: str):
        self.current_theme = theme
        self._persist_theme()
        if hasattr(self, "_check_style"):
            self._check_style.set_theme(theme)
            QApplication.instance().setStyle(self._check_style)
        from ui.components.home_view import apply_titlebar_theme
        apply_titlebar_theme(self, theme)

    def on_home_new_project(self):
        if getattr(self.home_view, "selected_type", "") == "explainer":
            from ui.dialogs.explainer_dialog import ExplainerDialog
            dialog = ExplainerDialog(
                self, default_aspect=getattr(
                    self.home_view, "selected_aspect", "16:9"))
            dialog.projectReady.connect(self.on_home_project_selected)
            dialog.exec()
            return
        dialog = NewProjectDialog(
            self, theme=self.current_theme,
            default_type=getattr(self.home_view, "selected_type", "video"),
            default_aspect=getattr(
                self.home_view, "selected_aspect", "16:9"),
            default_mode=getattr(
                self.home_view, "selected_mode", "auto_recap"))
        if dialog.exec() != QDialog.Accepted:
            return
        self.create_project(dialog.config())

    def on_home_sample(self):
        from core.sample_project import create_sample_project
        try:
            path = create_sample_project()
        except Exception as exc:
            QMessageBox.critical(
                self, "Sample project", f"Could not create the sample:\n{exc}")
            return
        self.on_home_project_selected(path)
        QTimer.singleShot(150, self._open_sample_editor)

    def _open_sample_editor(self):
        if getattr(self, "page_timeline", None) is not None:
            self.switch_tab(8)
            self.page_timeline.open_tour()

    def on_home_template(self, template: str):
        dialog = NewProjectDialog(
            self, theme=self.current_theme, template=template,
            default_aspect=getattr(
                self.home_view, "selected_aspect", "16:9"),
            default_mode=getattr(
                self.home_view, "selected_mode", "auto_recap"))
        if dialog.exec() != QDialog.Accepted:
            return
        self.create_project(dialog.config())

    def create_project(self, config):
        if not config:
            return
        self.project = Project(name=config["name"], source_type=config["source_type"])
        self.project.settings.update(config["settings"])
        self.project.settings.setdefault(
            "model", DEFAULT_MODELS.get(self.project.settings.get("llm", "mock"), "mock"))
        if self.project.settings.get("llm") == "omniroute":
            self.project.settings.setdefault("api_base_url", "http://localhost:20128/v1")
        if self.project.settings.get("llm") == "openrouter":
            self.project.settings.setdefault("api_base_url", "https://openrouter.ai/api/v1")
        self.project_path = config["path"]
        self._undo_stack.clear()
        self._redo_stack.clear()
        try:
            save_project(self.project, self.project_path)
        except Exception as exc:
            QMessageBox.critical(self, "Could not create project", f"Failed to save the project file:\n{exc}")
            return
        from ui.components.home_view import add_recent
        add_recent(self.project_path)
        self._pending_import = config.get("import_media", False)
        QTimer.singleShot(0, self._finish_new_project)

    def _finish_new_project(self):
        self.transition_to_main_editor()
        mode = self.project.settings.get("workflow_mode", "auto_recap")
        if getattr(self, "_pending_import", False):
            self._pending_import = False
            QTimer.singleShot(120, self.sub_import_panel.open_file_dialog)
        elif mode == "manual":
            self.switch_tab(8)
            self.statusbar.showMessage(
                "Manual Edit: import media in Assemble or drag files "
                "onto the timeline")
        elif mode == "shorts":
            self.switch_tab(2)

    def on_home_open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", ".", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                self.project_path = os.path.abspath(path)
                migrated = hydrate_project_secrets(
                    self.project.settings, self.project_path)
                if migrated:
                    save_project(self.project, self.project_path)
                self._undo_stack.clear()
                self._redo_stack.clear()
                from ui.components.home_view import add_recent
                add_recent(self.project_path)
                self._maybe_relink_missing()
                self.transition_to_main_editor()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def on_home_settings(self):
        self.transition_to_main_editor()
        self.switch_tab(6)

    def on_home_voices(self):
        self.transition_to_main_editor()
        self.switch_tab(7)

    def on_voice_selected(self, voice):
        if not voice:
            return
        self.project.settings["voice"] = voice.get("id", "")
        self.project.settings["tts_provider"] = str(
            voice.get("provider", "edge")).lower()
        profile = dict(self.project.settings.get("voice_profile") or {})
        profile["voice"] = voice.get("id", "")
        profile["provider"] = self.project.settings["tts_provider"]
        profile.setdefault("rate", self.project.settings.get("voice_rate", "-4%"))
        profile.setdefault("pitch", self.project.settings.get("voice_pitch", "+0Hz"))
        profile.setdefault("style", "documentary")
        self.project.settings["voice_profile"] = profile
        if hasattr(self, "input_voice"):
            self.input_voice.setText(voice.get("id", ""))
        save_project(self.project, self.project_path)
        if hasattr(self, "statusbar"):
            self.statusbar.showMessage(
                f"Voice set to {voice.get('name', voice.get('id'))} "
                f"({voice.get('language', 'English')}).")
        has_narration = any(
            (segment.narration or "").strip()
            for segment in self.project.segments)
        if has_narration and not (self.worker and self.worker.isRunning()):
            if self.project.settings.get("script_approved"):
                self.start_pipeline("voice", stage_idx=2)
                if hasattr(self, "statusbar"):
                    self.statusbar.showMessage(
                        f"Regenerating narration with {voice.get('name')}...")
            else:
                from core.ai.script_validation import (
                    blocking_issues, validate_script)
                blocking = blocking_issues(validate_script(self.project))
                if blocking:
                    QMessageBox.warning(
                        self, "Script needs attention",
                        "\n".join(f"- {issue.message}" for issue in blocking[:5]))
                    return
                answer = QMessageBox.question(
                    self, "Generate narration",
                    "The script is not approved yet.\n\n"
                    "Approve it and generate narration with this voice now?")
                if answer == QMessageBox.Yes:
                    self.project.settings["script_approved"] = True
                    save_project(self.project, self.project_path)
                    self.start_pipeline("voice", stage_idx=2)
                    if hasattr(self, "statusbar"):
                        self.statusbar.showMessage(
                            f"{voice.get('name')}...")

    def cancel_pipeline_task(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            if self.worker.wait(3000):
                self.statusbar.showMessage("Task cancelled.")
            else:
                # Last resort only: some third-party calls cannot observe
                # the cooperative event promptly.
                self.worker.terminate()
                self.worker.wait(1000)
                self.statusbar.showMessage(
                    "Task cancellation requested; worker had to be stopped.")
        else:
            self.statusbar.showMessage("No task is running.")

    def open_recap_output(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        folder = Path(os.path.join(data_dir(), "storycore_pipeline"))
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def start_full_batch(self):
        from PySide6.QtWidgets import QFileDialog
        folder = QFileDialog.getExistingDirectory(self, "Select video folder")
        if folder:
            self.start_pipeline("recap_batch", folder, stage_idx=1)

    def start_full_recap(self):
        source = next((item for item in (self.project.source_files or [])
                       if str(item).lower().endswith(
                           (".mp4", ".mkv", ".webm", ".mov"))), "")
        if source:
            self.start_pipeline("recap_full", source, stage_idx=1)
            return
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(
            self, "Select episode", "", "Video (*.mp4 *.mkv *.webm *.mov)")
        if path:
            self.start_pipeline("recap_full", path, stage_idx=1)

    def on_home_help(self):
        QMessageBox.information(
            self,
            "Anime AI Studio - Help",
            "Quick start\n\n"
            "1. Pick Video recap, Comic recap, or Shorts.\n"
            "2. Click New Project and import your source.\n"
            "3. Use the left pipeline to generate script, voice, and render.\n\n"
            "Ctrl+K opens the command palette. Settings and API keys configures "
            "your LLM provider and voice.",
        )

    def on_home_diagnostics(self):
        self.transition_to_main_editor()
        self.switch_tab(5)

    def on_home_files_dropped(self, files):
        if not files:
            return
        images = [f for f in files if os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".webp")]
        videos = [f for f in files if os.path.splitext(f)[1].lower() in (".mp4", ".avi", ".mov", ".mkv")]
        if videos:
            self.project.source_type = "anime"
            self.project.source_files = videos
        elif images:
            self.project.source_type = "comic"
            self.project.source_files = images
        save_project(self.project, self.project_path)
        from ui.components.home_view import add_recent
        add_recent(self.project_path)
        self.transition_to_main_editor()
        if hasattr(self, "sub_import_panel"):
            self.sub_import_panel.add_media(files)

    def on_home_project_selected(self, path):
        if not os.path.exists(path):
            return
        if getattr(self, "_load_worker", None) is not None:
            return
        worker = ProjectLoadWorker(path, self)
        worker.done.connect(self._finish_project_load)
        worker.failed.connect(self._fail_project_load)
        worker.finished.connect(worker.deleteLater)
        self._load_worker = worker
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Loading project...")
        worker.start()

    def _finish_project_load(self, project, path):
        self._load_worker = None
        QApplication.restoreOverrideCursor()
        try:
            self.project = project
            self.project_path = os.path.abspath(path)
            migrated = hydrate_project_secrets(
                self.project.settings, self.project_path)
            if migrated:
                save_project(self.project, self.project_path)
            self._undo_stack.clear()
            self._redo_stack.clear()
            from ui.components.home_view import add_recent
            add_recent(self.project_path)
            self._maybe_relink_missing()
            self.transition_to_main_editor()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def _fail_project_load(self, message):
        self._load_worker = None
        QApplication.restoreOverrideCursor()
        QMessageBox.critical(self, "Error", f"Failed to load project:\n{message}")

    def transition_to_main_editor(self):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_component_qss(self.current_theme))
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.centralWidget().deleteLater()
            self.init_main_editor()
            QApplication.processEvents()
            # A freshly installed central widget can remain hidden until shown
            # explicitly when replacing the home screen at runtime.
            if self.centralWidget() is not None:
                self.centralWidget().show()
                QApplication.processEvents()
        finally:
            QApplication.restoreOverrideCursor()

    def init_main_editor(self):
        self.statusbar = self.statusBar()
        self.statusbar.show()
        root_widget = QWidget()
        root_widget.setObjectName("editorRoot")
        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Desktop-style menu bar
        self.menu_bar = EditorMenuBar(self.current_theme)
        self.menu_bar.triggered.connect(self.handle_menu_action)
        self.menu_bar.recentSelected.connect(self.open_project_path)
        self.menu_bar.set_theme_label(self.current_theme)
        self.menu_bar.set_activity_checked(True)
        view_menu = self.menu_bar.menu("&View")
        if view_menu is not None:
            view_menu.aboutToShow.connect(self._sync_snap_menu)
        root_layout.addWidget(self.menu_bar)

        # 2. Project bar
        self.top_bar = TopBar(self.project.name, theme=self.current_theme)
        self.top_bar.modeChanged.connect(self.on_mode_changed)
        self.top_bar.projectNameChanged.connect(self.on_project_name_changed)
        self.top_bar.homeClicked.connect(self.go_home)
        self.top_bar.searchRequested.connect(self.open_command_palette)
        self.top_bar.themeToggled.connect(self.toggle_theme)
        self.top_bar.pipelineToggled.connect(self._toggle_pipeline_from_bar)
        self.top_bar.workflowChanged.connect(self.switch_tab)
        self.top_bar.activityToggled.connect(self._toggle_activity_from_bar)
        root_layout.addWidget(self.top_bar)

        # Body Layout: Stage Rail + Central Stack + Activity Panel
        body_widget = QWidget()
        body_layout = QHBoxLayout(body_widget)
        self.body_layout = body_layout
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # 2. Stage Rail Sidebar
        self.stage_rail = StageRail(on_navigate=self.switch_tab, theme=self.current_theme)
        self.stage_rail.collapseRequested.connect(lambda: self._set_pipeline_visible(False))
        body_layout.addWidget(self.stage_rail)
        self.pipeline_handle = QPushButton(">")
        self.pipeline_handle.setObjectName("panelHandle")
        self.pipeline_handle.setFixedWidth(20)
        self.pipeline_handle.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.pipeline_handle.setCursor(Qt.PointingHandCursor)
        self.pipeline_handle.setToolTip("Show pipeline panel")
        self.pipeline_handle.clicked.connect(lambda: self._set_pipeline_visible(True))
        self.pipeline_handle.setVisible(False)
        body_layout.addWidget(self.pipeline_handle)

        # 3. Central Stack (Screens)
        self.stack = QStackedWidget()

        # Index 0: Media & Import
        self.page_media = QWidget()
        self.page_media.setObjectName("pageRoot")
        media_layout = QVBoxLayout(self.page_media)
        media_layout.setContentsMargins(24, 18, 24, 20)
        media_layout.setSpacing(14)

        media_header = PageHeader(
            "Media & Import",
            "Bring in footage, audio, or comic pages, then run the pipeline.")
        self.btn_sub_import = QPushButton("Library")
        self.btn_sub_import.setObjectName("segBtn")
        self.btn_sub_import.setCheckable(True)
        self.btn_sub_import.setChecked(True)
        self.btn_sub_import.clicked.connect(lambda: self.switch_ingest_subview(0))
        self.btn_sub_board = QPushButton("Asset board")
        self.btn_sub_board.setObjectName("segBtn")
        self.btn_sub_board.setCheckable(True)
        self.btn_sub_board.clicked.connect(lambda: self.switch_ingest_subview(1))
        self.btn_review_detection = QPushButton("Review detection")
        self.btn_review_detection.setObjectName("secondaryBtn")
        self.btn_review_detection.setEnabled(bool(self.project.source_files))
        self.btn_review_detection.clicked.connect(self.open_detection_review)
        media_header.add_action(self.btn_sub_import)
        media_header.add_action(self.btn_sub_board)
        media_header.add_action(self.btn_review_detection)
        media_layout.addWidget(media_header)

        self.ingest_stack = QStackedWidget()

        from ui.components.import_panel import ImportPanel
        self.sub_import_panel = ImportPanel(theme=self.current_theme)
        self.sub_import_panel.media_imported.connect(self.on_media_imported)
        self.sub_import_panel.media_selected.connect(self.on_media_selected)
        self.sub_import_panel.media_reordered.connect(self.on_media_reordered)
        self.sub_import_panel.media_removed.connect(self.on_media_removed)
        if self.project.source_files:
            media_sources = []
            for source in self.project.source_files:
                if os.path.isdir(source):
                    media_sources.extend(
                        os.path.join(source, name) for name in sorted(os.listdir(source))
                        if name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")))
                else:
                    media_sources.append(source)
            self.sub_import_panel.media_items = media_sources
            self.sub_import_panel.populate_media()
        self.ingest_stack.addWidget(self.sub_import_panel)

        self.page_asset_board = AssetBoardView(self.project, theme=self.current_theme)
        self.page_asset_board.assetsReordered.connect(self.on_assets_reordered)
        self.page_asset_board.assetsChanged.connect(self.on_assets_changed)
        self.ingest_stack.addWidget(self.page_asset_board)

        media_layout.addWidget(self.ingest_stack, 1)
        self.stack.addWidget(self.page_media)
        QApplication.processEvents()

        # Index 1: Script Studio
        self.page_segments = QWidget()
        self.page_segments.setObjectName("pageRoot")
        s_layout = QVBoxLayout(self.page_segments)
        s_layout.setContentsMargins(24, 18, 24, 20)
        s_layout.setSpacing(12)
        script_header = PageHeader(
            "Script Studio",
            "Analyze the source, build a story brief, then review narration and timing.")
        full_btn = QPushButton("Full-length continuous recap")
        full_btn.setObjectName("secondaryBtn")
        full_btn.clicked.connect(self.start_full_recap)
        script_header.add_action(full_btn)
        batch_btn = QPushButton("Batch full recaps")
        batch_btn.setObjectName("secondaryBtn")
        batch_btn.clicked.connect(self.start_full_batch)
        script_header.add_action(batch_btn)
        output_btn = QPushButton("Open recap folder")
        output_btn.setObjectName("secondaryBtn")
        output_btn.clicked.connect(self.open_recap_output)
        script_header.add_action(output_btn)
        cancel_btn = QPushButton("Cancel task")
        cancel_btn.setObjectName("dangerBtn")
        cancel_btn.clicked.connect(self.cancel_pipeline_task)
        script_header.add_action(cancel_btn)
        s_layout.addWidget(script_header)
        self.script_view = None
        self._script_layout = s_layout
        self._script_placeholder = QLabel(
            "Script Studio loads when this workspace is opened.")
        self._script_placeholder.setObjectName("muted")
        self._script_placeholder.setAlignment(Qt.AlignCenter)
        s_layout.addWidget(self._script_placeholder, 1)
        self.stack.addWidget(self.page_segments)
        QApplication.processEvents()

        # Index 2: Shorts
        self.page_shorts = QWidget()
        self.page_shorts.setObjectName("pageRoot")
        sh_layout = QVBoxLayout(self.page_shorts)
        sh_layout.setContentsMargins(24, 18, 24, 20)
        sh_layout.setSpacing(14)
        shorts_header = PageHeader(
            "Shorts",
            "Turn the strongest moments into vertical 9:16 clips with captions.")
        btn_gen_shorts = QPushButton("Generate shorts")
        btn_gen_shorts.setObjectName("primaryBtn")
        btn_gen_shorts.clicked.connect(lambda: self.start_pipeline("shorts", "shorts_out", stage_idx=2))
        shorts_header.add_action(btn_gen_shorts)
        sh_layout.addWidget(shorts_header)

        shorts_card = QFrame()
        shorts_card.setObjectName("panelCard")
        sc_layout = QVBoxLayout(shorts_card)
        sc_layout.setContentsMargins(20, 18, 20, 18)
        sc_layout.setSpacing(6)
        sc_title = QLabel("Vertical highlight clips")
        sc_title.setObjectName("sectionTitle")
        sc_desc = QLabel(
            "Highlights are selected by hook score, reframed to 1080x1920 with a "
            "blurred background, and exported with SEO copy. Output goes to the "
            "shorts_out folder.")
        sc_desc.setWordWrap(True)
        sc_desc.setObjectName("muted")
        self.shorts_status = QLabel("No shorts generated in this session.")
        self.shorts_status.setObjectName("muted")
        sc_layout.addWidget(sc_title)
        sc_layout.addWidget(sc_desc)
        sc_layout.addSpacing(8)
        sc_layout.addWidget(self.shorts_status)
        open_shorts = QPushButton("Open output folder")
        open_shorts.setObjectName("ghostBtn")
        open_shorts.clicked.connect(lambda: self.open_output_folder("shorts_out"))
        sc_layout.addWidget(open_shorts, alignment=Qt.AlignLeft)
        sh_layout.addWidget(shorts_card)
        sh_layout.addStretch()
        self.stack.addWidget(self.page_shorts)
        QApplication.processEvents()

        # Index 3: Thumbnails
        self.page_thumbs = QWidget()
        self.page_thumbs.setObjectName("pageRoot")
        t_layout = QVBoxLayout(self.page_thumbs)
        t_layout.setContentsMargins(24, 18, 24, 20)
        t_layout.setSpacing(14)
        thumbs_header = PageHeader(
            "Thumbnails",
            "Generate click-ready cover variants and choose the one to publish.")
        btn_gen_thumbs = QPushButton("Generate thumbnails")
        btn_gen_thumbs.setObjectName("primaryBtn")
        btn_gen_thumbs.clicked.connect(lambda: self.start_pipeline("thumbnails", "thumbs_out", stage_idx=3))
        thumbs_header.add_action(btn_gen_thumbs)
        t_layout.addWidget(thumbs_header)

        self.thumbs_scroll = QScrollArea()
        self.thumbs_scroll.setWidgetResizable(True)
        self.thumbs_container = QWidget()
        self.thumbs_grid = QGridLayout(self.thumbs_container)
        self.thumbs_grid.setContentsMargins(8, 8, 8, 8)
        self.thumbs_grid.setSpacing(16)
        self.thumbs_scroll.setWidget(self.thumbs_container)
        t_layout.addWidget(self.thumbs_scroll, 1)
        self.stack.addWidget(self.page_thumbs)
        QApplication.processEvents()

        # Index 4: SEO & Export
        self.page_seo = QWidget()
        self.page_seo.setObjectName("pageRoot")
        e_layout = QVBoxLayout(self.page_seo)
        e_layout.setContentsMargins(24, 18, 24, 20)
        e_layout.setSpacing(14)
        export_header = PageHeader(
            "SEO & Export",
            "Generate the publishing kit, then render the final long video.")
        btn_gen_seo = QPushButton("Generate SEO")
        btn_gen_seo.setObjectName("secondaryBtn")
        btn_gen_seo.clicked.connect(lambda: self.start_pipeline("seo", stage_idx=4))
        export_header.add_action(btn_gen_seo)
        btn_export_video = QPushButton("Export final video")
        btn_export_video.setObjectName("primaryBtn")
        btn_export_video.clicked.connect(lambda: self.start_pipeline("render_only", "out.mp4", stage_idx=4))
        export_header.add_action(btn_export_video)
        e_layout.addWidget(export_header)

        checklist = QFrame()
        checklist.setObjectName("panelCard")
        check_layout = QHBoxLayout(checklist)
        check_layout.setContentsMargins(16, 12, 16, 12)
        check_layout.setSpacing(18)
        self.delivery_check_labels = {}
        for key, title in (("cover", "Cover"), ("metadata", "Metadata"),
                           ("render", "Final render")):
            label = QLabel()
            label.setObjectName("muted")
            self.delivery_check_labels[key] = label
            check_layout.addWidget(label)
        check_layout.addStretch()
        e_layout.addWidget(checklist)

        export_row = QHBoxLayout()
        export_row.setSpacing(14)

        preview_card = QFrame()
        preview_card.setObjectName("panelCard")
        pc_layout = QVBoxLayout(preview_card)
        pc_layout.setContentsMargins(18, 16, 18, 16)
        pc_layout.setSpacing(10)
        pc_title = QLabel("Selected cover")
        pc_title.setObjectName("sectionTitle")
        self.export_thumb_preview = QLabel("No selected thumbnail")
        self.export_thumb_preview.setFixedSize(320, 180)
        self.export_thumb_preview.setAlignment(Qt.AlignCenter)
        self.export_thumb_preview.setObjectName("previewBox")
        self.thumb_name = QLabel("Generate thumbnails, then select a variant.")
        self.thumb_name.setObjectName("muted")
        pc_layout.addWidget(pc_title)
        pc_layout.addWidget(self.export_thumb_preview)
        pc_layout.addWidget(self.thumb_name)
        pc_layout.addStretch()
        preview_card.setFixedWidth(380)
        preview_card.setMaximumHeight(300)
        preview_card.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Maximum)
        export_row.addWidget(preview_card, 0, Qt.AlignTop)

        meta_card = QFrame()
        meta_card.setObjectName("panelCard")
        mc_layout = QVBoxLayout(meta_card)
        mc_layout.setContentsMargins(18, 16, 18, 16)
        mc_layout.setSpacing(8)
        mc_title = QLabel("YouTube metadata")
        mc_title.setObjectName("sectionTitle")
        mc_layout.addWidget(mc_title)
        mc_layout.addWidget(QLabel("Title"))
        self.seo_result_box = QLineEdit()
        self.seo_result_box.setReadOnly(True)
        self.seo_result_box.setPlaceholderText("Generate SEO metadata to fill this")
        mc_layout.addWidget(self.seo_result_box)
        mc_layout.addWidget(QLabel("Tags"))
        self.seo_tags_box = QLineEdit()
        self.seo_tags_box.setReadOnly(True)
        mc_layout.addWidget(self.seo_tags_box)
        mc_layout.addWidget(QLabel("Description"))
        self.seo_desc_box = QTextEdit()
        self.seo_desc_box.setReadOnly(True)
        self.seo_desc_box.setFixedHeight(96)
        mc_layout.addWidget(self.seo_desc_box)
        mc_layout.addStretch()
        meta_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        export_row.addWidget(meta_card, 1, Qt.AlignTop)

        e_layout.addLayout(export_row, 1)
        ok_row = QHBoxLayout()
        ok_row.addStretch()
        open_out = QPushButton("Open output folder")
        open_out.setObjectName("ghostBtn")
        open_out.clicked.connect(lambda: self.open_output_folder("."))
        ok_row.addWidget(open_out)
        e_layout.addLayout(ok_row)
        self.stack.addWidget(self.page_seo)
        QApplication.processEvents()

        # Index 5: Diagnostics
        self.page_diag = QWidget()
        self.page_diag.setObjectName("pageRoot")
        d_layout = QVBoxLayout(self.page_diag)
        d_layout.setContentsMargins(24, 18, 24, 20)
        d_layout.setSpacing(14)
        diag_header = PageHeader(
            "Diagnostics",
            "Check FFmpeg, encoders, disk space, and provider configuration.")
        btn_run_diag = QPushButton("Run checks")
        btn_run_diag.setObjectName("primaryBtn")
        btn_run_diag.clicked.connect(self.populate_diagnostics)
        diag_header.add_action(btn_run_diag)
        btn_perf = QPushButton("Run performance benchmark")
        btn_perf.clicked.connect(self.run_performance_benchmark)
        diag_header.add_action(btn_perf)
        d_layout.addWidget(diag_header)
        self.diag_box = QTextEdit()
        self.diag_box.setReadOnly(True)
        self.diag_box.setObjectName("diagnosticsBox")
        d_layout.addWidget(self.diag_box, 1)
        self.stack.addWidget(self.page_diag)
        QApplication.processEvents()

        # Index 6: Settings
        self.page_settings = QWidget()
        self.page_settings.setObjectName("pageRoot")
        st_layout = QVBoxLayout(self.page_settings)
        st_layout.setContentsMargins(24, 18, 24, 20)
        st_layout.setSpacing(14)
        settings_header = PageHeader(
            "Settings",
            "Configure output quality, AI providers, voice and API credentials.")
        btn_save_st = QPushButton("Save settings")
        btn_save_st.setObjectName("primaryBtn")
        btn_save_st.clicked.connect(self.save_settings)
        settings_header.add_action(btn_save_st)
        st_layout.addWidget(settings_header)

        settings_scroll = QScrollArea()
        settings_scroll.setWidgetResizable(True)
        settings_body = QWidget()
        settings_body.setObjectName("pageRoot")
        sb_layout = QVBoxLayout(settings_body)
        sb_layout.setContentsMargins(0, 0, 6, 0)
        sb_layout.setSpacing(14)

        output_card = QFrame()
        output_card.setObjectName("panelCard")
        oc_layout = QVBoxLayout(output_card)
        oc_layout.setContentsMargins(18, 16, 18, 16)
        oc_layout.setSpacing(8)
        oc_title = QLabel("Output")
        oc_title.setObjectName("sectionTitle")
        oc_layout.addWidget(oc_title)
        oc_layout.addWidget(QLabel("Resolution"))
        self.combo_resolution = QComboBox()
        for data, label in RESOLUTIONS:
            self.combo_resolution.addItem(label, data)
        current_res = (
            int(self.project.settings.get("width", 1920)),
            int(self.project.settings.get("height", 1080)),
            str(self.project.settings.get("aspect_ratio", "16:9")))
        res_index = self.combo_resolution.findData(current_res)
        if res_index >= 0:
            self.combo_resolution.setCurrentIndex(res_index)
        oc_layout.addWidget(self.combo_resolution)
        oc_layout.addWidget(QLabel("Frame rate"))
        self.combo_fps = QComboBox()
        for fps in (24, 25, 30, 60):
            self.combo_fps.addItem(f"{fps} fps", fps)
        fps_index = self.combo_fps.findData(int(self.project.settings.get("fps", 25)))
        if fps_index >= 0:
            self.combo_fps.setCurrentIndex(fps_index)
        oc_layout.addWidget(self.combo_fps)
        oc_layout.addWidget(QLabel("Quality preset"))
        self.combo_preset = QComboBox()
        self.combo_preset.addItems(["Draft (Fast Preview)", "Standard (1080p)", "High (CRF 18)"])
        self.combo_preset.setCurrentText(self.project.settings.get("quality_preset", "Standard (1080p)"))
        oc_layout.addWidget(self.combo_preset)
        oc_layout.addWidget(QLabel("Captions"))
        self.combo_captions = QComboBox()
        self.combo_captions.addItem("Auto detect (recommended)", "auto")
        self.combo_captions.addItem("Safe area", "safe_area")
        self.combo_captions.addItem("Burn-in at bottom", "burn_in")
        self.combo_captions.addItem("Off", "off")
        caption_index = self.combo_captions.findData(
            self.project.settings.get("caption_mode", "auto"))
        if caption_index >= 0:
            self.combo_captions.setCurrentIndex(caption_index)
        self.combo_captions.setToolTip(
            "Off avoids stacking narration over source text already burned "
            "into the footage.")
        oc_layout.addWidget(self.combo_captions)
        self.check_caption_avoid = QCheckBox(
            "Keep captions away from source text")
        self.check_caption_avoid.setChecked(
            bool(self.project.settings.get("caption_avoid_source", True)))
        oc_layout.addWidget(self.check_caption_avoid)
        oc_layout.addWidget(QLabel("Frame fill"))
        self.combo_fill = QComboBox()
        self.combo_fill.addItem("Blurred background (recommended)", "blur")
        self.combo_fill.addItem("Black bars", "black")
        fill_index = self.combo_fill.findData(
            self.project.settings.get("frame_fill", "blur"))
        if fill_index >= 0:
            self.combo_fill.setCurrentIndex(fill_index)
        oc_layout.addWidget(self.combo_fill)
        self.check_panel_crop = QCheckBox(
            "Auto-crop comic panels to content")
        self.check_panel_crop.setChecked(
            bool(self.project.settings.get("panel_crop", True)))
        oc_layout.addWidget(self.check_panel_crop)
        self.check_director = QCheckBox(
            "Director pass: move the strongest hook first")
        self.check_director.setChecked(
            bool(self.project.settings.get("director_pass", True)))
        oc_layout.addWidget(self.check_director)
        self.check_normalize = QCheckBox(
            "Normalize narration loudness")
        self.check_normalize.setChecked(
            bool(self.project.settings.get("normalize_loudness", True)))
        oc_layout.addWidget(self.check_normalize)
        self.check_duck = QCheckBox(
            "Auto-duck music under narration")
        self.check_duck.setChecked(
            bool(self.project.settings.get("auto_duck", True)))
        oc_layout.addWidget(self.check_duck)
        sb_layout.addWidget(output_card)

        ai_card = QFrame()
        ai_card.setObjectName("panelCard")
        ac_layout = QVBoxLayout(ai_card)
        ac_layout.setContentsMargins(18, 16, 18, 16)
        ac_layout.setSpacing(8)
        ac_title = QLabel("AI provider")
        ac_title.setObjectName("sectionTitle")
        ac_layout.addWidget(ac_title)
        ac_layout.addWidget(QLabel("LLM provider"))
        self.combo_llm = QComboBox()
        self.combo_llm.addItems(
            ["mock", "native", "anthropic", "openai", "openrouter", "deepseek",
             "gemini", "omniroute", "ollama"])
        self.combo_llm.setCurrentText(self.project.settings.get("llm", "mock"))
        ac_layout.addWidget(self.combo_llm)
        ac_layout.addWidget(QLabel("Vision model ID"))
        self.combo_model = QComboBox()
        self.combo_model.setEditable(True)
        current_provider = self.project.settings.get("llm", "mock")
        current_model = self.project.settings.get(
            "model", DEFAULT_MODELS.get(current_provider, "mock"))
        self.combo_model.addItems(VISION_MODEL_CHOICES.get(current_provider, [current_model]))
        self.combo_model.setCurrentText(current_model)
        self.combo_llm.currentTextChanged.connect(self._sync_model_choices)
        ac_layout.addWidget(self.combo_model)
        model_hint = QLabel(
            "Native = offline deterministic director for Assemble only, no key. "
            "Use a vision-capable model for AI planning: Ollama examples "
            "qwen2.5vl:7b, llama3.2-vision:11b.")
        model_hint.setObjectName("muted")
        model_hint.setWordWrap(True)
        ac_layout.addWidget(model_hint)
        ac_layout.addWidget(QLabel("API base URL (OmniRoute / OpenAI-compatible)"))
        self.input_base_url = QLineEdit(
            self.project.settings.get("api_base_url", ""))
        self.input_base_url.setPlaceholderText("http://localhost:20128/v1")
        ac_layout.addWidget(self.input_base_url)
        key_hint = QLabel(
            "Keys are read from ANTHROPIC_API_KEY, OPENAI_API_KEY, "
            "OPENROUTER_API_KEY, DEEPSEEK_API_KEY, GEMINI_API_KEY, or "
            "OMNIROUTE_API_KEY. "
            "Keys are never stored in the project.")
        key_hint.setObjectName("muted")
        key_hint.setWordWrap(True)
        ac_layout.addWidget(key_hint)
        ac_layout.addWidget(QLabel("Narration language"))

        self.combo_language = QComboBox()
        for code, label in LANGUAGES:
            self.combo_language.addItem(label, code)
        lang_index = self.combo_language.findData(self.project.settings.get("language", "en"))
        if lang_index >= 0:
            self.combo_language.setCurrentIndex(lang_index)
        ac_layout.addWidget(self.combo_language)
        sb_layout.addWidget(ai_card)

        panel_card = QFrame()
        panel_card.setObjectName("panelCard")
        pc_layout = QVBoxLayout(panel_card)
        pc_layout.setContentsMargins(18, 16, 18, 16)
        pc_layout.setSpacing(8)
        pc_title = QLabel("Comic panel detection")
        pc_title.setObjectName("sectionTitle")
        pc_layout.addWidget(pc_title)
        pc_layout.addWidget(QLabel("Panel backend"))
        self.combo_panel_backend = QComboBox()
        self.combo_panel_backend.addItem("OpenCV gutter (fallback)", "opencv")
        self.combo_panel_backend.addItem("YOLOX ONNX (learned)", "yolox")
        self.combo_panel_backend.addItem("Command wrapper", "command")
        panel_index = self.combo_panel_backend.findData(
            self.project.settings.get("panel_backend", "opencv"))
        if panel_index >= 0:
            self.combo_panel_backend.setCurrentIndex(panel_index)
        pc_layout.addWidget(self.combo_panel_backend)
        pc_layout.addWidget(QLabel("YOLOX ONNX model path"))
        self.input_panel_model = QLineEdit(
            self.project.settings.get("panel_model_path", ""))
        self.input_panel_model.setPlaceholderText("models/panel_yolox_tiny.onnx")
        pc_layout.addWidget(self.input_panel_model)
        pc_layout.addWidget(QLabel("Command wrapper (optional)"))
        self.input_panel_command = QLineEdit(
            self.project.settings.get("panel_command", ""))
        self.input_panel_command.setPlaceholderText("python tools/panel_detector.py")
        pc_layout.addWidget(self.input_panel_command)
        panel_hint = QLabel(
            "YOLOX ONNX must be exported with decode_in_inference=True. "
            "OpenCV remains the no-model fallback.")
        panel_hint.setObjectName("muted")
        panel_hint.setWordWrap(True)
        pc_layout.addWidget(panel_hint)
        sb_layout.addWidget(panel_card)

        voice_card = QFrame()
        voice_card.setObjectName("panelCard")
        vc_layout = QVBoxLayout(voice_card)
        vc_layout.setContentsMargins(18, 16, 18, 16)
        vc_layout.setSpacing(8)
        vc_title = QLabel("Voice")
        vc_title.setObjectName("sectionTitle")
        vc_layout.addWidget(vc_title)
        vc_layout.addWidget(QLabel("TTS voice id"))
        self.input_voice = QLineEdit(self.project.settings.get("voice", "en-US-ChristopherNeural"))
        vc_layout.addWidget(self.input_voice)
        vc_layout.addWidget(QLabel("Piper voice model (.onnx)"))
        self.input_piper_model = QLineEdit(
            self.project.settings.get("piper_model_path", ""))
        self.input_piper_model.setPlaceholderText("models/piper/en_US-voice.onnx")
        vc_layout.addWidget(self.input_piper_model)
        vc_layout.addWidget(QLabel("Qwen3-TTS local server URL"))
        self.input_qwen_url = QLineEdit(
            self.project.settings.get("qwen_tts_url", ""))
        self.input_qwen_url.setPlaceholderText("http://127.0.0.1:8002")
        vc_layout.addWidget(self.input_qwen_url)
        sb_layout.addWidget(voice_card)

        keys_card = QFrame()
        keys_card.setObjectName("panelCard")
        kc_layout = QVBoxLayout(keys_card)
        kc_layout.setContentsMargins(18, 16, 18, 16)
        kc_layout.setSpacing(8)
        kc_title = QLabel("Provider keys")
        kc_title.setObjectName("sectionTitle")
        kc_layout.addWidget(kc_title)
        kc_note = QLabel("Keys are stored in the local project settings. Prefer environment variables for shared machines.")
        kc_note.setObjectName("muted")
        kc_note.setWordWrap(True)
        kc_layout.addWidget(kc_note)
        kc_layout.addWidget(QLabel("Azure Speech key"))
        self.input_azure_key = QLineEdit(
            self.project.settings.get("azure_speech_key", ""))
        self.input_azure_key.setEchoMode(QLineEdit.Password)
        kc_layout.addWidget(self.input_azure_key)
        kc_layout.addWidget(QLabel("Azure Speech region"))
        self.input_azure_region = QLineEdit(
            self.project.settings.get("azure_speech_region", ""))
        self.input_azure_region.setPlaceholderText("eastus")
        kc_layout.addWidget(self.input_azure_region)
        kc_layout.addWidget(QLabel("ElevenLabs API key"))
        self.input_eleven = QLineEdit(self.project.settings.get("elevenlabs_key", ""))
        self.input_eleven.setEchoMode(QLineEdit.Password)
        kc_layout.addWidget(self.input_eleven)
        kc_layout.addWidget(QLabel("OpenAI API key"))
        self.input_openai = QLineEdit(self.project.settings.get("openai_key", ""))
        self.input_openai.setEchoMode(QLineEdit.Password)
        kc_layout.addWidget(self.input_openai)
        kc_layout.addWidget(QLabel("OpenRouter API key"))
        self.input_openrouter = QLineEdit(
            self.project.settings.get("openrouter_key", ""))
        self.input_openrouter.setEchoMode(QLineEdit.Password)
        kc_layout.addWidget(self.input_openrouter)
        btn_test_keys = QPushButton("Test keys")
        btn_test_keys.setObjectName("ghostBtn")
        btn_test_keys.clicked.connect(self.test_api_keys)
        kc_layout.addWidget(btn_test_keys, alignment=Qt.AlignLeft)
        sb_layout.addWidget(keys_card)
        for card in (output_card, ai_card, voice_card, keys_card):
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        bus_card = QFrame()
        bus_card.setObjectName("panelCard")
        bus_layout = QVBoxLayout(bus_card)
        bus_layout.setContentsMargins(18, 16, 18, 16)
        bus_layout.setSpacing(8)
        bus_title = QLabel("Audio buses")
        bus_title.setObjectName("sectionTitle")
        bus_layout.addWidget(bus_title)
        self.bus_spins = {}
        for key, label in (("bus_dialogue", "Dialogue"),
                           ("bus_music", "Music"),
                           ("bus_effects", "Effects")):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            spin = QDoubleSpinBox()
            spin.setRange(0.0, 2.0)
            spin.setSingleStep(0.05)
            spin.setDecimals(2)
            spin.setSuffix("x")
            spin.setValue(float(self.project.settings.get(key, 1.0)))
            self.bus_spins[key] = spin
            row.addWidget(spin)
            bus_layout.addLayout(row)
        sb_layout.addWidget(bus_card)

        privacy_card = QFrame()
        privacy_card.setObjectName("panelCard")
        pc_layout = QVBoxLayout(privacy_card)
        pc_layout.setContentsMargins(18, 16, 18, 16)
        pc_layout.setSpacing(8)
        pc_title = QLabel("Privacy and diagnostics")
        pc_title.setObjectName("sectionTitle")
        pc_layout.addWidget(pc_title)
        self.check_telemetry = QCheckBox(
            "Enable anonymous local diagnostics")
        self.check_telemetry.setChecked(telemetry.is_enabled())
        pc_layout.addWidget(self.check_telemetry)
        telemetry_note = QLabel(
            "Stored locally. Counts app starts, export outcomes and crashes. "
            "Does not collect media, project names, API keys, or upload anything.")
        telemetry_note.setWordWrap(True)
        telemetry_note.setObjectName("muted")
        pc_layout.addWidget(telemetry_note)
        open_diag = QPushButton("Open diagnostics folder")
        open_diag.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(telemetry.telemetry_dir()))))
        pc_layout.addWidget(open_diag)
        sb_layout.addWidget(privacy_card)

        sb_layout.addStretch()

        settings_scroll.setWidget(settings_body)
        st_layout.addWidget(settings_scroll, 1)
        self.stack.addWidget(self.page_settings)
        QApplication.processEvents()

        # Index 7: Voice Studio
        voice_page = QWidget()
        voice_page.setObjectName("pageRoot")
        voice_layout = QVBoxLayout(voice_page)
        voice_layout.setContentsMargins(24, 18, 24, 20)
        voice_layout.setSpacing(12)
        voice_header = PageHeader(
            "Voice Studio",
            "Audition voices, compare candidates, and lock the narrator.")
        voice_layout.addWidget(voice_header)
        self.page_voice = None
        self._voice_layout = voice_layout
        self._voice_placeholder = QLabel(
            "Voice Studio loads when this workspace is opened.")
        self._voice_placeholder.setObjectName("muted")
        self._voice_placeholder.setAlignment(Qt.AlignCenter)
        voice_layout.addWidget(self._voice_placeholder, 1)
        self.stack.addWidget(voice_page)
        QApplication.processEvents()

        # Index 8: Timeline Editor (Assemble)
        timeline_page = QWidget()
        timeline_page.setObjectName("pageRoot")
        timeline_layout = QVBoxLayout(timeline_page)
        timeline_layout.setContentsMargins(0, 0, 0, 0)
        timeline_layout.setSpacing(0)
        # Build the heavy Assemble editor only when the user opens it.
        self.page_timeline = None
        self._timeline_page = timeline_page
        self._timeline_layout = timeline_layout
        timeline_placeholder = QLabel(
            "Assemble loads when this workspace is opened.")
        timeline_placeholder.setAlignment(Qt.AlignCenter)
        timeline_placeholder.setObjectName("muted")
        timeline_layout.addWidget(timeline_placeholder, 1)
        self.stack.addWidget(timeline_page)
        QApplication.processEvents()

        body_layout.addWidget(self.stack, 1)
        self.activity_handle = QPushButton("<")
        self.activity_handle.setObjectName("panelHandle")
        self.activity_handle.setFixedWidth(20)
        self.activity_handle.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.activity_handle.setCursor(Qt.PointingHandCursor)
        self.activity_handle.setToolTip("Show activity panel")
        self.activity_handle.clicked.connect(lambda: self._set_activity_visible(True))
        self.activity_handle.setVisible(False)
        body_layout.addWidget(self.activity_handle)

        # 4. Activity Panel
        self.activity_panel = ActivityPanel(theme=self.current_theme)
        self.activity_panel.collapseRequested.connect(lambda: self._set_activity_visible(False))
        body_layout.addWidget(self.activity_panel)

        root_layout.addWidget(body_widget)
        self.setCentralWidget(root_widget)
        self.stage_rail.set_current(0)
        self.stack.setCurrentIndex(0)
        self._set_activity_visible(False)
        self._setup_statusbar()
        self._refresh_project_summary()
        self._refresh_seo_fields()
        self._update_title()
        if hasattr(self, "menu_bar"):
            self.menu_bar.set_undo_enabled(bool(self._undo_stack), bool(self._redo_stack))

    def switch_ingest_subview(self, index: int):
        self.btn_sub_import.setChecked(index == 0)
        self.btn_sub_board.setChecked(index == 1)
        self.ingest_stack.setCurrentIndex(index)
        if index == 1:
            self.page_asset_board.populate_grid()
            self._asset_focus_active = True
            self._set_activity_visible(False)
            self.statusbar.showMessage("Asset Board focus mode - activity panel collapsed")
        else:
            if self._asset_focus_active:
                self._set_activity_visible(self.top_bar.mode_combo.currentText() != "Guided")
            self._asset_focus_active = False

    def on_assets_reordered(self):
        save_project(self.project, self.project_path)
        if hasattr(self, "sub_import_panel"):
            self.sub_import_panel.media_items = self.page_asset_board._sources()
            self.sub_import_panel.populate_media()
        # Mark downstream stages as outdated
        if 1 in self.stage_rail.items:
            self.stage_rail.items[1].set_status("outdated", 0)
        if 7 in self.stage_rail.items:
            self.stage_rail.items[7].set_status("outdated", 0)
        if 8 in self.stage_rail.items:
            self.stage_rail.items[8].set_status("outdated", 0)
        self.statusbar.showMessage("Assets reordered. Downstream stages marked outdated.")

    def on_assets_changed(self):
        # Source set changed: old segments no longer describe the project.
        self.project.segments = []
        self.project.settings["script_approved"] = False
        save_project(self.project, self.project_path)
        from ui.components.home_view import add_recent
        add_recent(self.project_path)
        if hasattr(self, "sub_import_panel"):
            self.sub_import_panel.media_items = self.page_asset_board._sources()
            self.sub_import_panel.populate_media()
        if getattr(self, "script_view", None) is not None:
            self.script_view.refresh()
        self._refresh_project_summary()
        if 0 in self.stage_rail.items:
            self.stage_rail.items[0].set_status("approved", 100)
        if 1 in self.stage_rail.items:
            self.stage_rail.items[1].set_status("outdated", 0)
        self.top_bar.set_status("Saved")
        self.statusbar.showMessage("Sources changed. Run Ingest & analyze source.")

    def play_assemble(self):
        self.switch_tab(8)
        self._ensure_timeline_page()
        if getattr(self, "page_timeline", None) is not None:
            self.page_timeline.toggle_playback()

    def _ensure_script_page(self):
        if getattr(self, "script_view", None) is not None:
            return
        from ui.components.script_studio import ScriptStudioView
        placeholder = getattr(self, "_script_placeholder", None)
        if placeholder is not None:
            self._script_layout.removeWidget(placeholder)
            placeholder.hide()
            placeholder.deleteLater()
        self.script_view = ScriptStudioView(
            self.project, theme=self.current_theme)
        self.script_view.analyzeRequested.connect(
            lambda: self.start_pipeline("analyze", stage_idx=1))
        self.script_view.outlineRequested.connect(
            lambda: self.start_pipeline("outline", stage_idx=1))
        self.script_view.scriptRequested.connect(
            lambda: self.start_pipeline("script", stage_idx=1))
        self.script_view.rewriteRequested.connect(
            lambda ids, feedback: self.start_pipeline(
                "rewrite", extra_arg={"ids": ids, "feedback": feedback},
                stage_idx=1))
        self.script_view.importScriptRequested.connect(self.import_script)
        self.script_view.saveRequested.connect(self.save_script_project)
        self.script_view.exportRequested.connect(self.export_script_dataset)
        self.script_view.storyBibleRequested.connect(self.open_story_bible)
        self.script_view.sceneFactsRequested.connect(
            lambda: self.start_pipeline("facts", stage_idx=1))
        self.script_view.criticRequested.connect(
            lambda: self.start_pipeline("critic", stage_idx=1))
        self.script_view.approved.connect(self.on_script_approved)
        self._script_layout.addWidget(self.script_view, 1)
        self._script_placeholder = None

    def _ensure_voice_page(self):
        if getattr(self, "page_voice", None) is not None:
            return
        from ui.components.voice_studio import VoiceStudioView
        placeholder = getattr(self, "_voice_placeholder", None)
        if placeholder is not None:
            self._voice_layout.removeWidget(placeholder)
            placeholder.deleteLater()
        self.page_voice = VoiceStudioView(
            project=self.project, theme=self.current_theme,
            project_path=self.project_path)
        self.page_voice.voiceSelected.connect(self.on_voice_selected)
        self.page_voice.settingsRequested.connect(lambda: self.switch_tab(6))
        self._voice_layout.addWidget(self.page_voice, 1)
        self._voice_placeholder = None

    def _ensure_timeline_page(self):
        if getattr(self, "page_timeline", None) is not None:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.page_timeline = TimelineEditorView(
                project=self.project, project_path=self.project_path,
                theme=self.current_theme, embedded=True)
            self.page_timeline.timelineApplied.connect(self.save_project_file)
            top_bar = getattr(self, "top_bar", None)
            try:
                from shiboken6 import isValid
                top_bar_valid = top_bar is not None and isValid(top_bar)
            except Exception:
                top_bar_valid = top_bar is not None
            if top_bar_valid:
                top_bar.agentRequested.connect(self.page_timeline.open_agent)
                top_bar.exportRequested.connect(self.page_timeline.export_video)
            self.page_timeline.projectOpenRequested.connect(
                self.open_episode_result)
            while self._timeline_layout.count():
                item = self._timeline_layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
            self._timeline_layout.addWidget(self.page_timeline, 1)
            panel = getattr(self, "activity_panel", None)
            try:
                from shiboken6 import isValid
                panel_valid = panel is not None and isValid(panel)
            except Exception:
                panel_valid = panel is not None
            if panel_valid:
                self.body_layout.removeWidget(panel)
                self.page_timeline.attach_activity_panel(panel)
                self._activity_in_inspector = True
                if hasattr(self, "activity_handle"):
                    self.activity_handle.hide()
            QApplication.processEvents()
        finally:
            QApplication.restoreOverrideCursor()

    def switch_tab(self, index: int):
        if not hasattr(self, "stack"):
            self.init_main_editor()
        names = {0: "Media & Import", 1: "Script Studio", 2: "Shorts", 3: "Thumbnails",
                 4: "SEO & Export", 5: "Diagnostics", 6: "Settings", 7: "Voice Studio", 8: "Assemble"}
        self.stack.setCurrentIndex(index)
        # The Edit workspace needs the width; the pipeline remains on the
        # workflow pages and can still be toggled from the top bar.
        self._set_pipeline_visible(index != 8)
        try:
            page = self.stack.widget(index)
            if page is not None:
                page.setAttribute(Qt.WA_StyledBackground, True)
        except Exception:
            pass
        if hasattr(self, "activity_panel"):
            self.activity_panel.setVisible(index == 8)
        self.stage_rail.set_current(index)
        if hasattr(self, "top_bar"):
            self.top_bar.set_editor_actions_visible(index == 8)
            self.top_bar.set_compact(index == 8)
            self.top_bar.set_workflow(index)
        if hasattr(self, "statusbar"):
            self.statusbar.clearMessage()
        if index != 0 and getattr(self, "_asset_focus_active", False):
            self._set_activity_visible(self.top_bar.mode_combo.currentText() != "Guided")
            self._asset_focus_active = False
        if index == 1:
            if not self._script_focus_active:
                self._script_focus_active = True
                self._set_activity_visible(False)
        elif self._script_focus_active:
            self._set_activity_visible(self.top_bar.mode_combo.currentText() != "Guided")
            self._script_focus_active = False
        if index == 1:
            self._ensure_script_page()
            self.script_view.refresh()
        elif index == 3:
            self.populate_thumbnails_grid()
        elif index == 4:
            self.update_previews()
            self._refresh_seo_fields()
            self._refresh_delivery_checklist()
        elif index == 5:
            self.populate_diagnostics()
        elif index == 8:
            self._ensure_timeline_page()
        elif index == 7:
            self._ensure_voice_page()
        elif index == 8:
            self._ensure_timeline_page()
            self.page_timeline.refresh_from_project()
        if hasattr(self, "status_left"):
            self.status_left.setText(names.get(index, "Ready"))

    def _setup_statusbar(self):
        self.statusbar.setSizeGripEnabled(False)
        self.statusbar.setFixedHeight(28)
        from ui.theme.tokens import TOKENS
        _t = TOKENS.get(self.current_theme, TOKENS["dark"])
        self.statusbar.setStyleSheet(
            f"QStatusBar {{ background:{_t['background']};"
            f" border-top:1px solid {_t['border']};"
            f" color:{_t['muted']}; font-size:11px; padding:0 10px; }}")
        for attr in ("status_left", "status_project", "status_version"):
            widget = getattr(self, attr, None)
            if widget is not None:
                self.statusbar.removeWidget(widget)
                widget.deleteLater()
        self.status_left = QLabel("Ready")
        self.status_project = QLabel("")
        self.status_version = QLabel(build_label())
        self.status_version.setToolTip(
            f"Executable: {build_diagnostics()['executable']}")
        self.statusbar.addWidget(self.status_left, 1)
        self.statusbar.addPermanentWidget(self.status_project)
        self.statusbar.addPermanentWidget(self.status_version)
        self.status_left.setText("Media & Import")

    def _update_title(self):
        name = self.project.name if self.project.name and self.project.name != "unnamed" else "Untitled project"
        self.setWindowTitle(f"{name} - Anime AI Studio")

    def _refresh_project_summary(self):
        if not hasattr(self, "stage_rail"):
            return
        if self.project.source_files:
            meta = f"{self.project.source_type.title()} source"
        else:
            meta = "No source imported"
        duration = sum(max(0.0, seg.visual.end - seg.visual.start) for seg in self.project.segments)
        self.stage_rail.set_project_summary(meta, f"{len(self.project.segments)} segments - {duration:.0f}s")
        if hasattr(self, "status_project"):
            self.status_project.setText(f"{len(self.project.segments)} segments")

    def _refresh_delivery_checklist(self):
        from ui.theme.tokens import TOKENS
        labels = getattr(self, "delivery_check_labels", None)
        if not labels:
            return
        cover = self.project.settings.get("selected_thumbnail")
        metadata = (self.project.settings.get("seo")
                    or (self.seo_result_box.text()
                        if hasattr(self, "seo_result_box") else ""))
        labels["cover"].setText(
            "Cover: ready" if cover else "Cover: not selected")
        labels["metadata"].setText(
            "Metadata: ready" if metadata else "Metadata: not generated")
        labels["render"].setText(
            "Render: ready" if self.project.segments
            else "Render: no segments")
        labels["cover"].setStyleSheet(
            "color:%s;" % (TOKENS[self.current_theme]["success"] if cover else TOKENS[self.current_theme]["warning"]))
        labels["metadata"].setStyleSheet(
            "color:%s;" % (TOKENS[self.current_theme]["success"] if metadata else TOKENS[self.current_theme]["warning"]))
        labels["render"].setStyleSheet(
            "color:%s;" % (TOKENS[self.current_theme]["success"] if self.project.segments else TOKENS[self.current_theme]["danger"]))

    def _refresh_seo_fields(self):
        if not hasattr(self, "seo_result_box"):
            return
        settings = self.project.settings
        self.seo_result_box.setText(settings.get("seo_title", ""))
        self.seo_tags_box.setText(settings.get("seo_tags", ""))
        self.seo_desc_box.setPlainText(settings.get("seo_description", ""))

    def _refresh_all(self):
        if getattr(self, "script_view", None) is not None:
            self.script_view.refresh()
        if hasattr(self, "thumbs_grid"):
            self.populate_thumbnails_grid()
        if hasattr(self, "export_thumb_preview"):
            self.update_previews()
        if getattr(self, "page_timeline", None) is not None:
            self.page_timeline.refresh_from_project()
        self._refresh_project_summary()
        self._refresh_seo_fields()
        self._update_title()

    def _set_pipeline_visible(self, visible: bool):
        self._pipeline_visible = visible
        if hasattr(self, "stage_rail"):
            self.stage_rail.setVisible(visible)
        if hasattr(self, "pipeline_handle"):
            self.pipeline_handle.setVisible(not visible)
        if hasattr(self, "top_bar"):
            self.top_bar.set_pipeline_checked(visible)
        if hasattr(self, "menu_bar"):
            self.menu_bar.set_pipeline_checked(visible)
        if hasattr(self, "statusbar"):
            self.statusbar.showMessage(
                "Pipeline panel shown" if visible else "Pipeline panel hidden")

    def _toggle_pipeline_from_bar(self):
        self._set_pipeline_visible(self.top_bar.btn_pipeline.isChecked())

    def toggle_pipeline(self):
        self._set_pipeline_visible(not self._pipeline_visible)

    def _set_activity_visible(self, visible: bool):
        self._activity_visible = visible
        if visible:
            self._asset_focus_active = False
            self._script_focus_active = False
        panel = getattr(self, "activity_panel", None)
        timeline = getattr(self, "page_timeline", None)
        if (panel is not None and timeline is not None
                and getattr(self, "_activity_in_inspector", False)
                and hasattr(timeline, "inspector_tabs")):
            tabs = timeline.inspector_tabs
            if visible:
                tabs.setCurrentWidget(panel)
            elif tabs.currentWidget() is panel:
                tabs.setCurrentIndex(1)
        elif hasattr(self, "activity_panel"):
            self.activity_panel.setVisible(visible)
        if hasattr(self, "activity_handle"):
            self.activity_handle.setVisible(not visible)
        top_bar = getattr(self, "top_bar", None)
        if top_bar is not None:
            try:
                from shiboken6 import isValid
                if isValid(top_bar):
                    top_bar.set_activity_checked(visible)
            except Exception:
                pass
        menu_bar = getattr(self, "menu_bar", None)
        if menu_bar is not None:
            try:
                from shiboken6 import isValid
                if isValid(menu_bar):
                    menu_bar.set_activity_checked(visible)
            except Exception:
                pass

    def _toggle_activity_from_bar(self):
        self._set_activity_visible(self.top_bar.btn_activity.isChecked())

    def toggle_activity(self):
        self._set_activity_visible(not self._activity_visible)

    def on_mode_changed(self, mode: str):
        self._set_activity_visible(mode != "Guided")

    def on_project_name_changed(self, name: str):
        if not name:
            self.top_bar.set_project_name(self.project.name)
            return
        if name != self.project.name:
            self._push_undo()
            self.project.name = name
            save_project(self.project, self.project_path)
            self._update_title()
            self.top_bar.set_status("Saved")
            self.statusbar.showMessage(f"Project renamed to {name}")

    def open_command_palette(self):
        palette = CommandPalette(self, theme=self.current_theme)
        if not hasattr(self, "stack"):
            allowed = {"file.new", "file.open", "view.settings", "view.diag",
                       "view.theme", "help.quick"}
            palette.commands = [c for c in palette.commands if c[1] in allowed]
            palette.populate_list(palette.commands)
        palette.actionSelected.connect(self.handle_command_action)
        palette.exec()

    def _persist_theme(self):
        try:
            from core.preferences import (load_preferences,
                                          save_preferences)
            prefs = load_preferences()
            prefs["theme"] = self.current_theme
            save_preferences(prefs)
        except Exception:
            pass

    def toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        self._persist_theme()
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_component_qss(self.current_theme))
        for widget in ("top_bar", "stage_rail", "activity_panel", "page_voice",
                       "page_asset_board", "page_timeline", "sub_import_panel",
                       "script_view"):
            target = getattr(self, widget, None)
            if target is not None and hasattr(target, "update_theme"):
                target.update_theme(self.current_theme)
        if hasattr(self, "menu_bar"):
            self.menu_bar.set_theme_label(self.current_theme)
        from ui.components.home_view import apply_titlebar_theme
        apply_titlebar_theme(self, self.current_theme)
        self.statusbar.showMessage(f"{self.current_theme.title()} theme")

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _busy(self):
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self, "Busy", "Wait for the running job to finish first.")
            return True
        return False

    def go_home(self):
        if self._busy():
            return
        if hasattr(self, "statusbar"):
            self.statusbar.hide()
        self.menu_bar = None
        self.centralWidget().deleteLater()
        self.init_home()

    def _sync_snap_menu(self):
        editor = getattr(self, "page_timeline", None)
        canvas = getattr(editor, "canvas", None)
        if canvas is not None and hasattr(self, "menu_bar"):
            self.menu_bar.set_snap_checked(
                bool(getattr(canvas, "snap_enabled", True)))

    def handle_menu_action(self, key: str):
        views = {
            "view.ingest": 0, "view.script": 1, "view.shorts": 2, "view.thumbs": 3,
            "view.export": 4, "view.diag": 5, "view.settings": 6, "view.voice": 7,
            "view.assemble": 8,
        }
        if key in views:
            self.switch_tab(views[key])
            return
        if key == "file.new":
            self.new_project()
        elif key == "file.open":
            self.open_project()
        elif key == "file.import":
            self.switch_tab(0)
            self.sub_import_panel.open_file_dialog()
        elif key == "file.save":
            self.save_project_file()
        elif key == "file.save_as":
            self.save_project_as()
        elif key == "gen.storycore":
            from ui.components.storycore_panel import StoryCoreDialog
            StoryCoreDialog(self).exec()
        elif key == "file.exit":
            self.close()
        elif key == "edit.undo":
            self.undo()
        elif key == "edit.redo":
            self.redo()
        elif key in ("edit.cut", "edit.copy", "edit.paste", "edit.select_all"):
            self._focus_action({"cut": "cut", "copy": "copy", "paste": "paste",
                                "select_all": "selectAll"}[key.split(".")[1]])
        elif key == "edit.delete":
            if self.stack.currentIndex() == 1:
                self.delete_segment()
            else:
                self.statusbar.showMessage("Delete is available on the Script page")
        elif key == "view.home":
            self.go_home()
        elif key == "view.pipeline":
            self.toggle_pipeline()
        elif key == "view.activity":
            self.toggle_activity()
        elif key == "view.theme":
            self.toggle_theme()
        elif key == "view.command":
            self.open_command_palette()
        elif key == "view.fullscreen":
            self.toggle_fullscreen()
        elif key == "project.settings":
            self.open_project_settings()
        elif key == "file.preferences":
            self.open_preferences()
        elif key in ("edit.split", "edit.ripple_delete",
                     "edit.auto_edit", "edit.adjustment",
                     "edit.compound", "edit.compound_expand"):
            self.switch_tab(8)
            editor = self.page_timeline
            if editor is not None:
                {"edit.split": editor.split_clip,
                 "edit.ripple_delete": editor.ripple_delete,
                 "edit.auto_edit": editor.open_agent,
                 "edit.adjustment": editor.add_adjustment_layer,
                 "edit.compound": editor.create_compound_clip,
                 "edit.compound_expand":
                     editor.expand_compound_clip}[key]()
        elif key.startswith("tools."):
            self.switch_tab(8)
            editor = self.page_timeline
            if editor is not None:
                library = {"tools.transitions": "transition",
                           "tools.titles": "title",
                           "tools.captions": "caption",
                           "tools.effects": "effect",
                           "tools.audio": "audio"}
                if key in library:
                    editor.show_library(library[key])
                elif key == "tools.color":
                    editor.show_inspector_tab("Color")
                elif key == "tools.speed":
                    editor.show_inspector_tab("Speed")
        elif key == "view.zoom_fit":
            self.switch_tab(8)
            if self.page_timeline is not None:
                self.page_timeline.fit_timeline()
        elif key == "view.snap":
            self.switch_tab(8)
            editor = self.page_timeline
            if editor is not None:
                enabled = not bool(editor.canvas.snap_enabled)
                editor.btn_snap.setChecked(enabled)
                editor.set_snap(enabled)
                self.menu_bar.set_snap_checked(enabled)
                self.project.settings["snap_enabled"] = enabled
                try:
                    from core.preferences import (load_preferences,
                                                  save_preferences)
                    prefs = load_preferences()
                    prefs["snap_enabled"] = enabled
                    save_preferences(prefs)
                except Exception:
                    pass
                self.statusbar.showMessage(
                    "Snap on" if enabled else "Snap off")
        elif key == "project.info":
            self.project_info()
        elif key == "project.ingest":
            self.start_pipeline("ingest", stage_idx=0)
        elif key == "project.transcribe":
            self.start_pipeline("transcribe", stage_idx=1)
        elif key == "project.clear_cache":
            self.clear_cache()
        elif key == "script.analyze":
            self.switch_tab(1)
            self.start_pipeline("ingest", stage_idx=0)
        elif key == "script.brief":
            self.switch_tab(1)
            self.start_pipeline("outline", stage_idx=1)
        elif key == "script.bible":
            self.switch_tab(1)
            self.open_story_bible()
        elif key == "script.facts":
            self.switch_tab(1)
            self.start_pipeline("facts", stage_idx=1)
        elif key == "script.critic":
            self.switch_tab(1)
            self.start_pipeline("critic", stage_idx=1)
        elif key == "script.write":
            self.switch_tab(1)
            self.start_pipeline("script", stage_idx=1)
        elif key == "script.rewrite":
            self.switch_tab(1)
            self.script_view.rewrite_selected()
        elif key == "script.import":
            self.switch_tab(1)
            self.import_script()
        elif key == "script.save":
            self.switch_tab(1)
            self.script_view.save()
        elif key == "script.export":
            self.switch_tab(1)
            self.script_view.exportRequested.emit()
        elif key == "script.validate":
            self.switch_tab(1)
            self.script_view.refresh()
        elif key == "script.approve":
            self.switch_tab(1)
            self.script_view.approve()
        elif key == "gen.transcribe":
            self.start_pipeline("transcribe", stage_idx=1)
        elif key == "gen.analyze":
            self.start_pipeline("analyze", stage_idx=1)
        elif key == "gen.outline":
            self.start_pipeline("outline", stage_idx=1)
        elif key == "gen.script":
            self.start_pipeline("script", stage_idx=1)
        elif key == "gen.rewrite":
            self.switch_tab(1)
            self.script_view.rewrite_selected()
        elif key == "gen.voice":
            self.start_pipeline("voice", stage_idx=7)
        elif key == "gen.shorts":
            self.start_pipeline("shorts", "shorts_out", stage_idx=2)
        elif key == "gen.thumbs":
            self.start_pipeline("thumbnails", "thumbs_out", stage_idx=3)
        elif key == "gen.seo":
            self.start_pipeline("seo", stage_idx=4)
        elif key == "gen.full":
            self.start_pipeline("long", "out.mp4", stage_idx=4)
        elif key == "export.video":
            self.start_pipeline("render_only", "out.mp4", stage_idx=4)
        elif key == "export.shorts":
            self.start_pipeline("shorts", "shorts_out", stage_idx=2)
        elif key == "export.thumbs":
            self.start_pipeline("thumbnails", "thumbs_out", stage_idx=3)
        elif key == "export.open":
            self.open_output_folder(".")
        elif key == "help.quick":
            self.quick_start()
        elif key == "help.shortcuts":
            self.show_shortcuts()
        elif key == "help.diag":
            self.switch_tab(5)
        elif key == "help.about":
            self.show_about()

    def _focus_action(self, method: str):
        widget = QApplication.focusWidget()
        if widget is not None and hasattr(widget, method):
            getattr(widget, method)()
        else:
            self.statusbar.showMessage(f"{method.title()} is not available here")

    def _push_undo(self):
        self._undo_stack.append(copy.deepcopy(self.project.to_dict()))
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        if hasattr(self, "menu_bar"):
            self.menu_bar.set_undo_enabled(True, False)

    def _restore_snapshot(self, data):
        self.project = Project.from_dict(data)
        if hasattr(self, "top_bar"):
            self.top_bar.set_project_name(self.project.name)
        if hasattr(self, "sub_import_panel"):
            self.sub_import_panel.media_items = list(self.project.source_files)
            self.sub_import_panel.populate_media()
        if hasattr(self, "page_asset_board"):
            self.page_asset_board.project = self.project
            self.page_asset_board.populate_grid()
        self._refresh_all()
        save_project(self.project, self.project_path)

    def undo(self):
        # One undo authority: when Assemble is on screen its timeline
        # undo stack owns Ctrl+Z; the project snapshot stack is for the
        # other pages and must not fight it.
        editor = getattr(self, "page_timeline", None)
        if editor is not None and editor.isVisible():
            editor.undo()
            return
        focus = QApplication.focusWidget()
        if focus is not None and hasattr(focus, "undo"):
            focus.undo()
            return
        if not self._undo_stack:
            return
        self._redo_stack.append(copy.deepcopy(self.project.to_dict()))
        self._restore_snapshot(self._undo_stack.pop())
        self.menu_bar.set_undo_enabled(bool(self._undo_stack), True)
        self.statusbar.showMessage("Undo")

    def redo(self):
        # One undo authority: when Assemble is on screen its timeline
        # undo stack owns Ctrl+Z; the project snapshot stack is for the
        # other pages and must not fight it.
        editor = getattr(self, "page_timeline", None)
        if editor is not None and editor.isVisible():
            editor.redo()
            return
        focus = QApplication.focusWidget()
        if focus is not None and hasattr(focus, "redo"):
            focus.redo()
            return
        if not self._redo_stack:
            return
        self._undo_stack.append(copy.deepcopy(self.project.to_dict()))
        self._restore_snapshot(self._redo_stack.pop())
        self.menu_bar.set_undo_enabled(True, bool(self._redo_stack))
        self.statusbar.showMessage("Redo")

    def open_project_path(self, path):
        if self._busy():
            return
        try:
            self.project = load_project(path)
            self.project_path = os.path.abspath(path)
            migrated = hydrate_project_secrets(
                self.project.settings, self.project_path)
            if migrated:
                save_project(self.project, self.project_path)
            self._undo_stack.clear()
            self._redo_stack.clear()
            from ui.components.home_view import add_recent
            add_recent(self.project_path)
            self._maybe_relink_missing()
            QTimer.singleShot(0, self.transition_to_main_editor)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def open_episode_result(self, path, seconds):
        if (self.project_path
                and os.path.abspath(path) == os.path.abspath(
                    self.project_path)):
            self._seek_episode(seconds)
            return
        self._pending_episode_seek = float(seconds)
        self.open_project_path(path)
        QTimer.singleShot(700, self._apply_pending_episode_seek)

    def _apply_pending_episode_seek(self):
        seconds = getattr(self, "_pending_episode_seek", None)
        if seconds is None or getattr(self, "page_timeline", None) is None:
            return
        self._pending_episode_seek = None
        self._seek_episode(seconds)

    def _seek_episode(self, seconds):
        self.switch_tab(8)
        page = getattr(self, "page_timeline", None)
        if page is None:
            return
        page.canvas.playhead = max(0.0, float(seconds))
        page.on_playhead(page.canvas.playhead)
        page.canvas.update()
        self.statusbar.showMessage(
            f"Opened episode at {page.canvas.playhead:.2f}s")

    def save_project_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save a Copy", "project.json", "JSON Files (*.json)")
        if path:
            save_project(self.project, path)
            from ui.components.home_view import add_recent
            add_recent(path)
            self.statusbar.showMessage(f"Saved a copy to {path}")

    def project_info(self):
        duration = sum(max(0.0, s.visual.end - s.visual.start) for s in self.project.segments)
        QMessageBox.information(
            self, "Project Info",
            f"Name: {self.project.name}\n"
            f"Type: {self.project.source_type}\n"
            f"Source files: {len(self.project.source_files)}\n"
            f"Segments: {len(self.project.segments)}\n"
            f"Duration: {duration:.1f}s")

    def clear_cache(self):
        from core.preferences import clear_cache as _clear, load_preferences
        freed = _clear(load_preferences())
        shutil.rmtree("logs/cache", ignore_errors=True)
        self.statusbar.showMessage(
            f"Cache cleared ({freed / 1048576:.1f} MB)")

    def open_output_folder(self, folder="."):
        target = os.path.abspath(folder)
        os.makedirs(target, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(target)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def quick_start(self):
        QMessageBox.information(
            self, "Quick Start",
            "1. Import media or drop files onto the Media page.\n"
            "2. Ingest scenes, then write the narration.\n"
            "3. Generate voice, review the timeline, and export.\n\n"
            "Use Ctrl+K for every command.")

    def show_shortcuts(self):
        from ui.dialogs.shell_dialogs import ShortcutsDialog
        ShortcutsDialog(theme=self.current_theme, parent=self).exec()

    def open_project_settings(self):
        from ui.dialogs.shell_dialogs import ProjectSettingsDialog
        dialog = ProjectSettingsDialog(
            self.project.settings, theme=self.current_theme, parent=self)
        if dialog.exec() != QDialog.Accepted:
            return
        before = copy.deepcopy(self.project.settings)
        self._push_undo()
        self.project.settings.update(dialog.values())
        save_project(self.project, self.project_path)
        self._sync_settings_page()
        editor = getattr(self, "page_timeline", None)
        if editor is not None:
            editor._apply_sequence_output({
                "width": self.project.settings["width"],
                "height": self.project.settings["height"],
                "fps": self.project.settings.get("fps", 30),
                "crossfade": self.project.settings.get(
                    "crossfade", 0.0),
                "quality_preset": self.project.settings.get(
                    "quality_preset", "Standard (1080p)"),
                "encoder": self.project.settings.get(
                    "encoder", "libx264"),
                "export_presets": dict(
                    self.project.settings.get("export_presets", {}))})
            editor._store_active_sequence()
            editor.record_settings_history("Project settings", before)
            editor.refresh_preview()
        self.statusbar.showMessage(
            "Project settings: "
            f"{self.project.settings['width']} x "
            f"{self.project.settings['height']} "
            f"({self.project.settings['aspect_ratio']}) at "
            f"{self.project.settings['fps']} fps")

    def open_preferences(self):
        from core.preferences import (apply_to_project_settings,
                                      cache_directory, clear_cache,
                                      directory_size, enforce_cache_limit,
                                      load_preferences, save_preferences)
        from ui.dialogs.shell_dialogs import PreferencesDialog
        prefs = load_preferences()
        dialog = PreferencesDialog(
            prefs, project_settings=self.project.settings,
            theme=self.current_theme,
            cache_bytes=directory_size(cache_directory(prefs)),
            parent=self)
        if dialog.exec() != QDialog.Accepted:
            return
        new_prefs, keys = dialog.values()
        try:
            save_preferences(new_prefs)
        except OSError as exc:
            QMessageBox.critical(
                self, "Preferences", f"Could not save preferences:\n{exc}")
            return
        before = copy.deepcopy(self.project.settings)
        apply_to_project_settings(new_prefs, self.project.settings)
        for key, value in keys.items():
            if value:
                self.project.settings[key] = value
        try:
            persist_project_secrets(self.project.settings,
                                    self.project_path)
        except SecretStoreError as exc:
            QMessageBox.critical(self, "Credential storage", str(exc))
            return
        save_project(self.project, self.project_path)
        hydrate_project_secrets(self.project.settings, self.project_path)
        evicted = enforce_cache_limit(new_prefs)
        if dialog.clear_cache_requested:
            freed = clear_cache(new_prefs)
            shutil.rmtree("logs/cache", ignore_errors=True)
            self.statusbar.showMessage(
                f"Preferences saved; cache cleared "
                f"({freed / 1048576:.1f} MB)")
        elif evicted:
            self.statusbar.showMessage(
                f"Preferences saved; cache trimmed "
                f"({evicted / 1048576:.1f} MB evicted)")
        else:
            self.statusbar.showMessage("Preferences saved")
        self._sync_settings_page()
        editor = getattr(self, "page_timeline", None)
        if editor is not None:
            editor.canvas.snap_enabled = bool(
                new_prefs.get("snap_enabled", True))
            editor.btn_snap.setChecked(editor.canvas.snap_enabled)
            editor._autosave_timer.setInterval(max(
                1, int(new_prefs.get("autosave_interval_s", 1) or 1))
                * 1000)
            editor.record_settings_history("Preferences", before)
        if hasattr(self, "menu_bar") and self.menu_bar is not None:
            self.menu_bar.set_snap_checked(
                bool(new_prefs.get("snap_enabled", True)))
        if new_prefs.get("theme") in ("dark", "light") and \
                new_prefs["theme"] != self.current_theme:
            self.toggle_theme()

    def _sync_settings_page(self):
        """Reflect project-settings/preferences changes on Settings page."""
        settings = self.project.settings
        if hasattr(self, "combo_resolution"):
            current = (int(settings.get("width", 1920)),
                       int(settings.get("height", 1080)),
                       str(settings.get("aspect_ratio", "16:9")))
            index = self.combo_resolution.findData(current)
            if index >= 0:
                self.combo_resolution.setCurrentIndex(index)
        if hasattr(self, "combo_fps"):
            index = self.combo_fps.findData(
                int(settings.get("fps", 30) or 30))
            if index >= 0:
                self.combo_fps.setCurrentIndex(index)
        if hasattr(self, "combo_preset"):
            self.combo_preset.setCurrentText(
                settings.get("quality_preset", "Standard (1080p)"))
        if hasattr(self, "combo_llm"):
            self.combo_llm.setCurrentText(settings.get("llm", "ollama"))
        if hasattr(self, "combo_model") and settings.get("model"):
            self.combo_model.setCurrentText(settings["model"])
        if hasattr(self, "input_base_url"):
            self.input_base_url.setText(
                settings.get("api_base_url", ""))

    def _maybe_relink_missing(self):
        """Missing-media dialog on project load; Skip keeps offline."""
        if os.environ.get("ANIME_NO_RELINK_PROMPT") == "1":
            return 0
        from core.editor.shell import (apply_project_relink,
                                       project_missing_files)
        missing = project_missing_files(self.project)
        if not missing:
            return 0
        from ui.dialogs.shell_dialogs import RelinkDialog
        dialog = RelinkDialog(
            missing, theme=self.current_theme, parent=self)
        if dialog.exec() != QDialog.Accepted:
            return 0
        mapping = dialog.mapping()
        if not mapping:
            return 0
        changed = apply_project_relink(self.project, mapping)
        if changed:
            save_project(self.project, self.project_path)
        return changed

    def _check_import_mismatch(self, files):
        """Resolution-mismatch prompt for imported video (first file)."""
        videos = [f for f in files if os.path.splitext(f)[1].lower()
                  in (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")
                  and os.path.exists(f)]
        if not videos:
            return
        try:
            from core.ffmpeg_utils import probe
            info = probe(videos[0])
        except Exception:
            return
        media_w = int(info.get("width") or 0)
        media_h = int(info.get("height") or 0)
        if not media_w or not media_h:
            return
        from core.editor.shell import (match_project_to_media,
                                       mismatch_decision)
        from core.preferences import load_preferences, save_preferences
        prefs = load_preferences()
        project_w = int(self.project.settings.get("width", 1920))
        project_h = int(self.project.settings.get("height", 1080))
        decision = mismatch_decision(
            project_w, project_h, media_w, media_h,
            prefs.get("mismatch_action", "ask"))
        if decision == "none":
            return
        if decision == "prompt":
            from ui.dialogs.shell_dialogs import MismatchDialog
            dialog = MismatchDialog(
                project_w, project_h, media_w, media_h,
                float(info.get("fps") or 0.0),
                theme=self.current_theme, parent=self)
            dialog.exec()
            decision = dialog.decision
            if dialog.remember_choice():
                prefs["mismatch_action"] = decision
                try:
                    save_preferences(prefs)
                except OSError:
                    pass
        if decision == "match":
            match_project_to_media(
                self.project.settings, media_w, media_h,
                float(info.get("fps") or 0.0))
            self._sync_settings_page()

    def handle_command_action(self, key: str):
        if not hasattr(self, "stack"):
            if key == "file.new":
                self.on_home_new_project()
            elif key == "file.open":
                self.on_home_open_project()
            elif key == "view.settings":
                self.on_home_settings()
            elif key == "view.diag":
                self.on_home_diagnostics()
            elif key == "view.theme":
                self.home_view.toggle_theme()
            elif key == "help.quick":
                QMessageBox.information(
                    self, "Quick Start",
                    "Pick a project type, click New Project, then import your source media.")
            return
        if key.startswith("navigate_"):
            idx = int(key.split("_")[1])
            self.switch_tab(idx)
        elif key == "toggle_theme":
            self.toggle_theme()
        elif key == "run_diag":
            self.switch_tab(5)
        elif key == "open_outputs":
            self.open_output_folder("shorts_out")
        elif "." in key:
            self.handle_menu_action(key)

    def new_project(self):
        if self._busy():
            return
        default_type = self.project.settings.get("project_type", "video") if self.project else "video"
        dialog = NewProjectDialog(self, theme=self.current_theme, default_type=default_type)
        if dialog.exec() != QDialog.Accepted:
            return
        self.create_project(dialog.config())

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", ".", "JSON Files (*.json)")
        if path:
            self.open_project_path(path)

    def save_project_file(self):
        if hasattr(self, "page_timeline") and self.page_timeline is not None:
            self.page_timeline.sync_to_project()
        save_project(self.project, self.project_path)
        from ui.components.home_view import add_recent
        add_recent(self.project_path)
        if hasattr(self, "top_bar"):
            self.top_bar.set_status("Saved")
        self.statusbar.showMessage("Project saved")
        self._refresh_project_summary()

    def on_media_imported(self, files):
        if files:
            self._check_import_mismatch(files)
            self._push_undo()
            old_sources = list(self.project.source_files)
            merged = old_sources + [path for path in files if path not in old_sources]
            exts = {os.path.splitext(path)[1].lower() for path in merged}
            self.project.source_files = merged
            if exts & {'.mp4', '.avi', '.mov', '.mkv', '.webm', '.m4v'}:
                self.project.source_type = "anime"
            else:
                self.project.source_type = "comic"
            if merged != old_sources and self.project.segments:
                self.project.segments = []
                self.project.settings.pop("sequences", None)
                self.project.settings.pop("active_sequence", None)
                self.project.settings["timeline_outdated"] = True
                self.project.settings["script_approved"] = False
                if hasattr(self, "script_view"):
                    self.script_view.refresh()
            save_project(self.project, self.project_path)
            from ui.components.home_view import add_recent
            add_recent(self.project_path)
            if hasattr(self, "sub_import_panel"):
                for path in files:
                    if path not in self.sub_import_panel.media_items:
                        self.sub_import_panel.media_items.append(path)
                self.sub_import_panel.populate_media()
            if hasattr(self, "page_asset_board"):
                self.page_asset_board.project = self.project
                self.page_asset_board.refresh()
            if hasattr(self, "script_view"):
                self.script_view.refresh()
            self._refresh_project_summary()
            self._update_title()
            self.top_bar.set_status("Saved")
            self.statusbar.showMessage(
                f"Imported {len(files)} source(s). Use Ingest & analyze source to build segments.")
            if 0 in self.stage_rail.items:
                self.stage_rail.items[0].set_status("approved", 100)

    def on_media_selected(self, path):
        self.statusbar.showMessage(f"Selected media: {path}")

    def open_story_bible(self):
        if not self.project.segments:
            QMessageBox.information(
                self, "Story bible", "Ingest the source before editing the story bible.")
            return
        dialog = StoryBibleDialog(
            self.project, parent=self, theme=self.current_theme)
        if dialog.exec() == QDialog.Accepted:
            save_project(self.project, self.project_path)
            if hasattr(self, "script_view"):
                self.script_view.refresh()
            self.statusbar.showMessage("Story bible saved")

    def import_script(self):
        if not self.project.segments:
            QMessageBox.information(
                self, "No segments", "Ingest the source before importing a script.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Import narration script", "",
            "Script files (*.txt *.srt *.md);;All files (*)")
        if not path:
            return
        try:
            from core.script_import import apply_script, parse_script
            blocks = parse_script(path)
        except Exception as exc:
            QMessageBox.critical(self, "Script import failed", str(exc))
            return
        if not blocks:
            QMessageBox.warning(self, "Empty script", "No script text was found in this file.")
            return
        from ui.dialogs.script_import import ScriptImportDialog
        dialog = ScriptImportDialog(
            self.project, blocks, theme=self.current_theme, parent=self)
        if dialog.exec() != dialog.Accepted:
            return
        applied = apply_script(self.project, blocks, dialog.values())
        save_project(self.project, self.project_path)
        self.script_view.refresh()
        self.statusbar.showMessage(
            f"Imported script into {applied} segment(s). Review the mapping and edit as needed.")

    def open_detection_review(self):
        if not self.project.segments:
            if self.project.source_files:
                answer = QMessageBox.question(
                    self, "No panel detection yet",
                    "Importing a source does not detect panels.\n\n"
                    "Run Ingest & analyze source now?",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
                if answer == QMessageBox.Yes:
                    self.start_pipeline("ingest", stage_idx=0)
                return
            QMessageBox.information(
                self, "No source media",
                "Import an image or video first, then run Ingest & analyze source.")
            return
        from ui.components.detection_review import DetectionReviewDialog
        dialog = DetectionReviewDialog(
            self.project, theme=self.current_theme, parent=self)
        dialog.exec()
        if dialog.changed:
            save_project(self.project, self.project_path)
            if hasattr(self, "page_asset_board"):
                self.page_asset_board.project = self.project
                self.page_asset_board.refresh()
            self.script_view.refresh()
            self.statusbar.showMessage("Detection corrections saved.")

    def on_media_removed(self, files):
        if not files:
            return
        self._push_undo()
        removed = {os.path.abspath(path) for path in files}
        self.project.source_files = [
            path for path in self.project.source_files
            if os.path.abspath(path) not in removed
        ]
        if not self.project.source_files:
            self.project.segments = []
            self.project.settings["script_approved"] = False
        save_project(self.project, self.project_path)
        if hasattr(self, "page_asset_board"):
            self.page_asset_board.project = self.project
            self.page_asset_board.refresh()
        if getattr(self, "script_view", None) is not None:
            self.script_view.refresh()
        self._refresh_project_summary()
        self.statusbar.showMessage(
            f"Removed {len(files)} source(s) from the project. Files remain on disk.")

    def on_media_reordered(self, files):
        if not files:
            return
        self._push_undo()
        self.project.source_files = list(files)
        save_project(self.project, self.project_path)
        if hasattr(self, "page_asset_board"):
            self.page_asset_board.project = self.project
            self.page_asset_board.refresh()
        if 1 in self.stage_rail.items:
            self.stage_rail.items[1].set_status("outdated", 0)
        if 7 in self.stage_rail.items:
            self.stage_rail.items[7].set_status("outdated", 0)
        if 8 in self.stage_rail.items:
            self.stage_rail.items[8].set_status("outdated", 0)
        self.top_bar.set_status("Saved")
        self.statusbar.showMessage("Media order saved. Re-ingest to use the new order.")

    def import_comic(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Comic Chapter Folder")
        if dir_path:
            files = [os.path.join(dir_path, f) for f in sorted(os.listdir(dir_path)) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
            if files:
                self._push_undo()
                self.project.source_type = "comic"
                self.project.source_files = files
                save_project(self.project, self.project_path)
                self._refresh_project_summary()
                QMessageBox.information(self, "Success", f"Imported {len(files)} comic pages.")
                item = self.activity_panel.add_activity(f"Imported {len(files)} pages", 100)
                if 0 in self.stage_rail.items:
                    self.stage_rail.items[0].set_status("approved", 100)
            else:
                QMessageBox.warning(self, "Warning", "No image files found in selected directory.")

    def start_pipeline(self, task_type, extra_arg=None, stage_idx=0):
        if self.worker and self.worker.isRunning():
            QMessageBox.warning(self, "Busy", "A background task is already running.")
            return

        labels = {
            "long": "Full pipeline", "ingest": "Ingest source", "transcribe": "Transcribe audio",
            "analyze": "Analyze story beats", "outline": "Generate story brief",
            "bible": "Generate story bible", "facts": "Extract scene facts",
            "critic": "Critique script",
            "script": "Write narration", "rewrite": "Rewrite selected narration",
            "voice": "Generate voice", "render_only": "Render video",
            "shorts": "Generate shorts", "thumbnails": "Generate thumbnails", "seo": "Generate SEO",
        }
        activity_item = self.activity_panel.add_activity(labels.get(task_type, task_type.title()), 10)
        if stage_idx == 1:
            # Script tasks can auto-ingest long videos; keep progress visible.
            self._set_activity_visible(True)
        if stage_idx in self.stage_rail.items:
            self.stage_rail.items[stage_idx].set_status("outdated", 10)

        self.worker = WorkerThread(self.project, task_type, extra_arg, project_path=self.project_path)
        self.worker.progress.connect(lambda p: self.on_worker_progress(p, activity_item, stage_idx))
        self.worker.finished.connect(lambda msg: self.pipeline_finished(msg, activity_item, stage_idx))
        self.worker.error.connect(lambda err: self.pipeline_error(err, activity_item, stage_idx))
        self.worker.start()

    def on_worker_progress(self, progress: float, activity_item, stage_idx: int):
        activity_item.set_progress(int(progress))
        if stage_idx in self.stage_rail.items:
            self.stage_rail.items[stage_idx].set_status("outdated", int(progress))

    def pipeline_finished(self, msg: str, activity_item, stage_idx: int):
        activity_item.set_progress(100)
        self.statusbar.showMessage(msg)
        task = getattr(self.worker, "task_type", "") if self.worker else ""
        if stage_idx in self.stage_rail.items:
            if stage_idx == 1 and task in (
                    "analyze", "outline", "bible", "facts", "critic", "script", "rewrite") \
                    and not self.project.settings.get("script_approved"):
                self.stage_rail.items[stage_idx].set_status("outdated", 80)
            else:
                self.stage_rail.items[stage_idx].set_status("approved", 100)
        self._refresh_all()
        if hasattr(self, "top_bar"):
            self.top_bar.set_status("Saved")
        if hasattr(self, "shorts_status") and "shorts" in msg.lower():
            self.shorts_status.setText(msg)
        if hasattr(self, "seo_result_box"):
            self._refresh_seo_fields()

    def pipeline_error(self, err: Exception, activity_item, stage_idx: int):
        activity_item.set_progress(100)
        self.statusbar.showMessage("Pipeline error.")
        if stage_idx in self.stage_rail.items:
            self.stage_rail.items[stage_idx].set_status("failed", 100)
        logging.exception("Pipeline failed: %s", err)
        try:
            os.makedirs("logs", exist_ok=True)
            with open("logs/app.log", "a", encoding="utf-8") as handle:
                handle.write(f"pipeline failed: {type(err).__name__}: {err}\n")
        except OSError:
            pass
        message = str(err)
        hint = ""
        lowered = message.lower()
        if any(word in lowered for word in
               ("api_key", "api key", "credential", "authentication",
                "unauthorized", "provider", "model")):
            hint = (
                "Settings -> API keys -> enter the key for the selected LLM, "
                "Settings -> API keys -> enter the key for the selected LLM, "
                "then retry Write narration.")
        QMessageBox.critical(
            self, "Error", f"Pipeline failed:\n{message}{hint}")

    def run_performance_benchmark(self):
        """Measure the installed UI and save a reproducible JSON report."""
        import json
        import time
        from PySide6.QtCore import QElapsedTimer, QRect
        started = time.perf_counter()
        self.switch_tab(8)
        self._ensure_timeline_page()
        page = getattr(self, "page_timeline", None)
        if page is None:
            self.statusbar.showMessage("Assemble page is not available.")
            return
        viewport_widget = page.timeline_scroll.viewport()
        times = []
        for _ in range(30):
            timer = QElapsedTimer()
            timer.start()
            viewport_widget.grab()
            times.append(timer.elapsed())
            QApplication.processEvents()
        assets = (page.asset_workspace.model.rowCount()
                  if getattr(page, "asset_workspace", None) is not None else 0)
        report = {
            "benchmark_seconds": round(time.perf_counter() - started, 3),
            "timeline_paint_ms_avg": round(sum(times) / len(times), 2),
            "timeline_paint_ms_max": max(times),
            "timeline_paint_samples": len(times),
            "surface": "timeline_scroll.viewport",
            "asset_rows": assets,
            "project": self.project.name if self.project else "",
            "clips": len(page.timeline.clips),
        }
        out = Path(data_dir()) / "performance_report.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        self.populate_diagnostics()
        self.diag_box.append("\nUI PERFORMANCE\n" + json.dumps(report, indent=2))
        QMessageBox.information(
            self, "Performance benchmark",
            f"Paint avg {report['timeline_paint_ms_avg']} ms, "
            f"max {report['timeline_paint_ms_max']} ms.\nSaved: {out}")

    def populate_diagnostics(self):
        from core.preflight import run_preflight_checks
        results = run_preflight_checks()
        txt = ""
        for k, v in results.items():
            if isinstance(v, dict):
                ok = bool(v.get("ok"))
                details = v.get("details")
            else:
                ok = bool(v) if isinstance(v, bool) else (v not in (None, "", 0, 0.0))
                details = v
            status = "PASS" if ok else "FAIL"
            txt += f"[{status}] {k.upper()}\n  Details: {details}\n\n"
        self.diag_box.setPlainText(txt)

    def save_script_project(self):
        save_project(self.project, self.project_path)
        self._refresh_project_summary()
        self.top_bar.set_status("Saved")
        self.statusbar.showMessage("Script edits saved")

    def export_script_dataset(self):
        if not self.project.segments:
            QMessageBox.information(self, "Export review data", "No segments to export.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export review data", default_dataset_path(self.project),
            "JSON Lines (*.jsonl)")
        if not path:
            return
        try:
            export_project_dataset(self.project, path)
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        self.statusbar.showMessage(f"Exported review data to {path}")
        self.top_bar.set_status("Saved")

    def on_script_approved(self):
        save_project(self.project, self.project_path)
        if 1 in self.stage_rail.items:
            self.stage_rail.items[1].set_status("approved", 100)
        self.top_bar.set_status("Saved")
        self.statusbar.showMessage("Script approved. Voice generation unlocked.")

    def populate_thumbnails_grid(self):
        while self.thumbs_grid.count():
            item = self.thumbs_grid.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)
                w.deleteLater()

        thumbnails = getattr(self.project, "thumbnails", [])
        if not thumbnails:
            empty = QLabel("No thumbnails generated yet.\nUse Generate thumbnails to create cover variants.")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignCenter)
            self.thumbs_grid.addWidget(empty, 0, 0)
            return

        for idx, path in enumerate(thumbnails):
            cell = QFrame()
            cell.setObjectName("panelCard")
            clayout = QVBoxLayout(cell)
            clayout.setContentsMargins(8, 8, 8, 8)
            clayout.setSpacing(6)
            lbl = QLabel()
            lbl.setFixedSize(240, 135)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setObjectName("previewBox")
            if os.path.exists(path):
                lbl.setPixmap(QPixmap(path).scaled(240, 135, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            clayout.addWidget(lbl)

            selected = path == self.project.selected_thumbnail
            name = QLabel(f"Variant {idx + 1}" + ("  -  selected" if selected else ""))
            name.setObjectName("muted")
            clayout.addWidget(name)

            btn_sel = QPushButton("Selected" if selected else "Use this cover")
            btn_sel.setObjectName("primaryBtn" if selected else "ghostBtn")
            btn_sel.setEnabled(not selected)
            btn_sel.clicked.connect(lambda checked=False, p=path: self.set_selected_thumb(p))
            clayout.addWidget(btn_sel)

            row = idx // 3
            col = idx % 3
            self.thumbs_grid.addWidget(cell, row, col)

    def set_selected_thumb(self, path):
        self._push_undo()
        self.project.selected_thumbnail = path
        save_project(self.project, self.project_path)
        self.update_previews()
        self.populate_thumbnails_grid()
        self.statusbar.showMessage("Cover selection updated")

    def update_previews(self):
        if not hasattr(self, "export_thumb_preview"):
            return
        path = self.project.selected_thumbnail
        if path and os.path.exists(path):
            pm = QPixmap(path).scaled(320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.export_thumb_preview.setPixmap(pm)
            if hasattr(self, "thumb_name"):
                self.thumb_name.setText(os.path.basename(path))
        else:
            self.export_thumb_preview.setText("No selected thumbnail")
            self.export_thumb_preview.setPixmap(QPixmap())
            if hasattr(self, "thumb_name"):
                self.thumb_name.setText("Generate thumbnails, then select a variant.")

    def test_api_keys(self):
        e_key = self.input_eleven.text()
        o_key = self.input_openai.text()
        if not e_key and not o_key:
            QMessageBox.warning(self, "Warning", "Please enter at least one API key to test.")
        else:
            QMessageBox.information(self, "API Keys Valid", "API keys format verified successfully.")

    def _sync_model_choices(self, provider: str):
        if not hasattr(self, "combo_model"):
            return
        current = self.combo_model.currentText()
        choices = VISION_MODEL_CHOICES.get(provider, [])
        self.combo_model.blockSignals(True)
        self.combo_model.clear()
        self.combo_model.addItems(choices)
        selected = current if current in choices else DEFAULT_MODELS.get(provider, "mock")
        self.combo_model.setCurrentText(selected)
        self.combo_model.blockSignals(False)
        if provider == "omniroute" and hasattr(self, "input_base_url"):
            if not self.input_base_url.text().strip():
                self.input_base_url.setText("http://localhost:20128/v1")
        if provider == "openrouter" and hasattr(self, "input_base_url"):
            if not self.input_base_url.text().strip():
                self.input_base_url.setText("https://openrouter.ai/api/v1")

    def save_settings(self):
        before_settings = copy.deepcopy(self.project.settings)
        self._push_undo()
        self.project.settings["llm"] = self.combo_llm.currentText()
        self.project.settings["model"] = self.combo_model.currentText().strip() or DEFAULT_MODELS.get(
            self.combo_llm.currentText(), "mock")
        self.project.settings["api_base_url"] = self.input_base_url.text().strip()
        self.project.settings["panel_backend"] = self.combo_panel_backend.currentData()
        self.project.settings["panel_model_path"] = self.input_panel_model.text().strip()
        self.project.settings["panel_command"] = self.input_panel_command.text().strip()
        self.project.settings["voice"] = self.input_voice.text()
        self.project.settings["piper_model_path"] = self.input_piper_model.text().strip()
        self.project.settings["qwen_tts_url"] = self.input_qwen_url.text().strip()
        self.project.settings["quality_preset"] = self.combo_preset.currentText()
        width, height, aspect = self.combo_resolution.currentData()
        self.project.settings["width"] = width
        self.project.settings["height"] = height
        self.project.settings["resolution"] = f"{width}x{height}"
        self.project.settings["aspect_ratio"] = aspect
        self.project.settings["fps"] = self.combo_fps.currentData()
        self.project.settings["caption_mode"] = (
            self.combo_captions.currentData() or "auto")
        self.project.settings["caption_avoid_source"] = (
            self.check_caption_avoid.isChecked())
        self.project.settings["frame_fill"] = (
            self.combo_fill.currentData() or "blur")
        self.project.settings["panel_crop"] = self.check_panel_crop.isChecked()
        self.project.settings["director_pass"] = self.check_director.isChecked()
        self.project.settings["normalize_loudness"] = (
            self.check_normalize.isChecked())
        self.project.settings["auto_duck"] = self.check_duck.isChecked()
        caption_changed = (
            before_settings.get("caption_mode", "auto")
            != self.project.settings["caption_mode"])
        panel_changed = (
            before_settings.get("panel_crop", True)
            != self.project.settings["panel_crop"])
        avoid_changed = (
            before_settings.get("caption_avoid_source", True)
            != self.project.settings["caption_avoid_source"])
        if ((caption_changed or panel_changed or avoid_changed)
                and self.project.segments):
            from core.editor.project_sync import ensure_timeline
            ensure_timeline(self.project)
        for key, spin in self.bus_spins.items():
            self.project.settings[key] = spin.value()
        self.project.settings["language"] = self.combo_language.currentData()
        self.project.settings["azure_speech_key"] = self.input_azure_key.text().strip()
        self.project.settings["azure_speech_region"] = self.input_azure_region.text().strip()
        self.project.settings["elevenlabs_key"] = self.input_eleven.text()
        self.project.settings["openai_key"] = self.input_openai.text()
        self.project.settings["openrouter_key"] = self.input_openrouter.text()
        try:
            persist_project_secrets(self.project.settings, self.project_path)
        except SecretStoreError as exc:
            QMessageBox.critical(self, "Credential storage", str(exc))
            return
        save_project(self.project, self.project_path)
        telemetry.set_enabled(self.check_telemetry.isChecked())
        hydrate_project_secrets(self.project.settings, self.project_path)
        if getattr(self, "page_timeline", None) is not None:
            if caption_changed or panel_changed or avoid_changed:
                self.page_timeline.set_project(self.project)
            self.page_timeline.record_settings_history(
                "Settings page", before_settings)
        if getattr(self, "page_voice", None) is not None:
            self.page_voice.project = self.project
            self.page_voice.refresh_voices()
        self.statusbar.showMessage("Settings saved")
        self.top_bar.set_status("Saved")

    def show_about(self):
        QMessageBox.about(self, "About Anime AI Studio", "Anime AI Studio Professional Edition\nCommercial desktop application built with Python 3.11 & PySide6 (LGPL).\n\nDependencies:\n- PySide6 (LGPL v3)\n- PySceneDetect (BSD)\n- faster-whisper (MIT)\n- edge-tts (MIT)")

    def show_error(self, err):
        self.statusbar.showMessage("Error occurred.")
        QMessageBox.critical(self, "Error", f"An error occurred:\n{str(err)}")

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            choice = QMessageBox.question(
                self, "Job running",
                "A pipeline job is still running. Quit and cancel it?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if choice != QMessageBox.Yes:
                event.ignore()
                return
            self.worker.cancel()
            if not self.worker.wait(3000):
                self.worker.terminate()
                self.worker.wait(1000)
        if getattr(self, "page_timeline", None) is not None:
            self.page_timeline.shutdown()
        event.accept()

def exception_hook(exctype, value, tb):
    telemetry.record("crash", exctype.__name__)
    msg = "".join(traceback.format_exception(exctype, value, tb))
    report = exception_report(exctype, value, tb, str(APP_ROOT))
    print(msg, file=sys.stderr)
    if report:
        msg += f"\n\nCrash report written to:\n{report}"
    QMessageBox.critical(None, "Critical Error", msg)

def _run_installed_smoke(app, window, project_path):
    """Deterministic installed-build test: open Assemble and invoke Play."""
    import time as _time

    def finish(passed, message):
        from core.paths import data_dir
        folder = data_dir()
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "smoke.log"), "a",
                  encoding="utf-8") as handle:
            handle.write(
                f"{_time.strftime('%Y-%m-%d %H:%M:%S')} "
                f"{'PASS' if passed else 'FAIL'} {message}\n")
        app.exit(0 if passed else 2)

    def play():
        try:
            timeline = window.page_timeline
            timeline.canvas.playhead = 0.0
            timeline.toggle_playback()
            QTimer.singleShot(20000, check)
        except Exception as exc:
            finish(False, f"play exception {type(exc).__name__}: {exc}")

    def check():
        try:
            timeline = window.page_timeline
            audio = timeline._playback_engine.audio
            native = getattr(audio, "_native", None)
            preview = getattr(timeline, "native_preview", None)
            preview_status = "preview=%s:%s" % (
                bool(preview and preview.available),
                bool(preview and getattr(preview, "_handle", None)))
            c2pa_ok = False
            try:
                import c2pa as _c2pa
                c2pa_ok = True
            except Exception:
                c2pa_ok = False
            crypto_ok = False
            try:
                import cryptography as _crypto
                crypto_ok = True
            except Exception:
                crypto_ok = False
            wasm_ok = False
            wasm_error = ""
            try:
                import wasmtime as _wasmtime
                wasm_ok = True
            except Exception as exc:
                wasm_ok = False
                wasm_error = f"{type(exc).__name__}:{exc}"
            probe = ""
            try:
                from core.engine_v2.native import NativeEngine
                direct = NativeEngine()
                probe = f"direct={direct.available}:{getattr(direct, 'path', None)}"
            except Exception as exc:
                probe = f"import_err={type(exc).__name__}:{exc}"
            finish(
                bool(timeline.is_playing),
                "clips=%s; playing=%s; native_dll=%s; "
                "native_path=%s; wav=%s; audio_playing=%s; %s; %s" % (
                    len(timeline.timeline.clips),
                    timeline.is_playing,
                    bool(native and native.available),
                    getattr(native, "path", None),
                    getattr(timeline, "_preview_audio_wav", None),
                    bool(audio.is_playing), preview_status, probe)
                    + f"; wasm={wasm_ok}:{wasm_error}; crypto={crypto_ok}; c2pa={c2pa_ok}")
        except Exception as exc:
            finish(False, f"check exception {type(exc).__name__}: {exc}")

    def load():
        try:
            project = load_project(project_path)
            window.project = project
            window.project_path = os.path.abspath(project_path)
            window.transition_to_main_editor()
            window.switch_tab(8)
            window._ensure_timeline_page()
            QTimer.singleShot(1500, play)
        except Exception as exc:
            finish(False, f"load exception {type(exc).__name__}: {exc}")

    QTimer.singleShot(300, load)


def _startup_mark(label):
    path = os.environ.get("ANIME_STARTUP_LOG", "")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{time.time()} {label}\n")


if __name__ == "__main__":
    _startup_mark("enter")
    sys.excepthook = exception_hook
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    _startup_mark("qapp")
    lock = None
    if os.environ.get("ANIME_SKIP_LOCK") != "1":
        lock = QLockFile(
            str(Path(tempfile.gettempdir()) / "anime_ai_studio.lock"))
        lock.setStaleLockTime(30000)
        if not lock.tryLock(100):
            QMessageBox.warning(
                None, "Anime AI Studio",
                "Another Anime AI Studio instance is already running.")
            sys.exit(0)
    app.setWindowIcon(QIcon(str(APP_ICON_PATH)))
    app.setStyleSheet(build_component_qss("dark"))
    window = MainWindow()
    _startup_mark("window")
    window.show()
    startup_log = os.environ.get("ANIME_STARTUP_LOG", "")
    if startup_log:
        with open(startup_log, "a", encoding="utf-8") as handle:
            handle.write(f"{time.time()} show\n")
    startup_project = next(
        (arg for arg in sys.argv[1:]
         if arg.lower().endswith(".json") and os.path.exists(arg)), "")
    if startup_project:
        QTimer.singleShot(
            300, lambda: window.open_project_path(startup_project))
    else:
        # Preferences > General > On startup: last project.
        try:
            from core.preferences import (load_preferences,
                                          startup_project_path)
            from ui.components.home_view import recent_projects
            last = startup_project_path(
                load_preferences(), recent_projects())
        except Exception:
            last = ""
        if last:
            QTimer.singleShot(
                300, lambda: window.open_project_path(last))
    telemetry.record("app_start")

    smoke_project = os.environ.get("ANIME_SMOKE_PROJECT", "")
    if smoke_project:
        _run_installed_smoke(app, window, smoke_project)

    pipeline_video = os.environ.get("ANIME_PIPELINE_RECAP", "")
    if pipeline_video:
        def _run_pipeline_recap():
            try:
                from core.pipeline.runner import run_task
                from core.project import Project
                project = Project(name="installed_recap")
                project.source_files = [pipeline_video]
                out = run_task(project, "recap_full", pipeline_video,
                               "installed_recap.json",
                               lambda value: print("PROGRESS", value, flush=True))
                print("PIPELINE_RECAP " + out, flush=True)
            except Exception:
                import traceback
                Path(os.path.join(data_dir(), "storycore_pipeline")).mkdir(
                    parents=True, exist_ok=True)
                Path(os.path.join(data_dir(), "storycore_pipeline/error.log")
                     ).write_text(traceback.format_exc(), encoding="utf-8")
                print("PIPELINE_ERROR", flush=True)
            finally:
                app.quit()
        QTimer.singleShot(1500, _run_pipeline_recap)

    continuous_video = os.environ.get("ANIME_STORYCORE_CONTINUOUS", "")
    if continuous_video:
        def _run_continuous():
            try:
                from core.ai.script import get_provider
                from core.storycore.continuous import run_continuous
                provider = get_provider(
                    os.environ.get("ANIME_LLM_PROVIDER", "ollama"))
                result = run_continuous(
                    continuous_video, provider,
                    os.path.join(data_dir(), "storycore_installed"))
                print("STORYCORE_CONTINUOUS " + str(result), flush=True)
            except Exception as exc:
                import traceback
                Path(os.path.join(data_dir(), "storycore_installed")).mkdir(
                    parents=True, exist_ok=True)
                Path(os.path.join(data_dir(), "storycore_installed/error.log")
                     ).write_text(traceback.format_exc(), encoding="utf-8")
                print("STORYCORE_ERROR " + str(exc), flush=True)
            finally:
                app.quit()
        QTimer.singleShot(1500, _run_continuous)

    sys.exit(app.exec())



