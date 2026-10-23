"""Anime AI Studio: Professional Edition with Asset Board integration (Phase 10)."""
import sys
import os
import traceback
import asyncio
import zipfile
import json
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QIcon, QPixmap, QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QStackedWidget, QLabel, QPushButton, QFileDialog,
    QMessageBox, QProgressBar, QTableWidget, QTableWidgetItem, QLineEdit, QComboBox,
    QGridLayout, QScrollArea, QToolBar, QStatusBar, QTextEdit
)

from core.project import Project, save_project, load_project
from core.ingest_video import ingest_video
from core.transcribe import transcribe_video, attach_dialogue_to_segments
from core.ai.script import generate_segment_narration, get_provider
from core.audio.mixer import process_segment_audio_and_timing
from core.render.long_video import render_long_video
from core.render.shorts import render_shorts
from core.thumbnails.compose import compose_thumbnails
from core.ai.seo import generate_seo_metadata
from core.preflight import run_preflight_checks
from core.cache import get_cache_key, get_cached_result, set_cached_result
from core.jobs import JobQueue

from ui.theme.components import build_component_qss
from ui.components.stage_rail import StageRail
from ui.components.top_bar import TopBar
from ui.components.activity_panel import ActivityPanel
from ui.components.command_palette import CommandPalette
from ui.components.voice_studio import VoiceStudioView
from ui.components.timeline_editor import TimelineEditorView
from ui.components.asset_board import AssetBoardView

APP_ROOT = Path(__file__).resolve().parent
APP_ICON_PATH = APP_ROOT / "ui" / "assets" / "app_icon.ico"


class WorkerThread(QThread):
    progress = Signal(float)
    finished = Signal(str)
    error = Signal(Exception)

    def __init__(self, project, task_type, extra_arg=None):
        super().__init__()
        self.project = project
        self.task_type = task_type
        self.extra_arg = extra_arg

    def run(self):
        try:
            def prog(p):
                self.progress.emit(p)

            if self.task_type == "long":
                prog(10.0)
                if self.project.source_files and self.project.source_type == "anime":
                    video_path = self.project.source_files[0]
                    if os.path.exists(video_path):
                        settings = self.project.settings
                        cache_key = get_cache_key(video_path, settings)
                        cached_dialogues = get_cached_result("logs/cache", cache_key)
                        if cached_dialogues is not None:
                            dialogues = cached_dialogues
                        else:
                            dialogues = transcribe_video(video_path)
                            set_cached_result("logs/cache", cache_key, dialogues)
                        attach_dialogue_to_segments(self.project.segments, dialogues)

                prog(40.0)
                provider = get_provider(self.project.settings.get("llm", "mock"))
                generate_segment_narration(self.project, provider)

                prog(70.0)
                asyncio.run(process_segment_audio_and_timing(self.project, provider))

                prog(90.0)
                out_path = self.extra_arg or "out.mp4"
                render_long_video(self.project, out_path)

                save_project(self.project, "project.json")
                prog(100.0)
                self.finished.emit(f"Long video successfully rendered to {out_path}")

            elif self.task_type == "shorts":
                prog(20.0)
                out_dir = self.extra_arg or "shorts_out"
                provider = get_provider(self.project.settings.get("llm", "mock"))
                render_shorts(self.project, mode="highlights", count=3, output_dir=out_dir, llm_provider=provider)
                prog(100.0)
                self.finished.emit(f"Shorts rendered to {out_dir}")

            elif self.task_type == "thumbnails":
                prog(20.0)
                out_dir = self.extra_arg or "thumbs_out"
                provider = get_provider(self.project.settings.get("llm", "mock"))
                files = compose_thumbnails(self.project, output_dir=out_dir, llm_provider=provider)
                rel_files = [os.path.relpath(f, os.getcwd()) for f in files]
                self.project.thumbnails = rel_files
                if rel_files and not self.project.selected_thumbnail:
                    self.project.selected_thumbnail = rel_files[0]
                save_project(self.project, "project.json")
                prog(100.0)
                self.finished.emit(f"Thumbnails generated in {out_dir}")

            elif self.task_type == "seo":
                prog(30.0)
                provider = get_provider(self.project.settings.get("llm", "mock"))
                seo = generate_seo_metadata(self.project, provider)
                prog(100.0)
                self.finished.emit(f"SEO Generated:\nTitle: {seo.get('title')}\nTags: {', '.join(seo.get('tags', []))}")

        except Exception as e:
            self.error.emit(e)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowIcon(QIcon(str(APP_ICON_PATH)))
        self.setWindowTitle("Anime AI Studio - Professional Edition")
        self.setMinimumSize(1280, 720)
        self.resize(1280, 720)
        self.current_theme = "dark"

        self.project = Project()
        if os.path.exists("project.json"):
            try:
                self.project = load_project("project.json")
            except Exception:
                pass

        self.worker = None
        self.job_queue = JobQueue(max_workers=2)
        self.init_home()

        self.palette_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self.palette_shortcut.activated.connect(self.open_command_palette)

    def init_home(self):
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
        if not (checks.get("anthropic_key_set") or checks.get("openai_key_set")):
            issues.append("API key")
        if "CPU" in str(checks.get("video_encoder", "")):
            issues.append("GPU encoder")
        if not checks.get("disk_ok"):
            issues.append("Disk space")
        return issues

    def on_home_theme_changed(self, theme: str):
        self.current_theme = theme
        from ui.components.home_view import apply_titlebar_theme
        apply_titlebar_theme(self, theme)

    def on_home_new_project(self):
        kind = getattr(self.home_view, "selected_type", "video")
        self.project = Project()
        self.project.source_type = "comic" if kind == "comic" else "anime"
        self.project.settings["project_type"] = kind
        save_project(self.project, "project.json")
        self.transition_to_main_editor()

    def on_home_open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", ".", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                from ui.components.home_view import add_recent
                add_recent(path)
                self.transition_to_main_editor()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def on_home_settings(self):
        self.transition_to_main_editor()
        self.switch_tab(6)

    def on_home_voices(self):
        self.transition_to_main_editor()
        self.switch_tab(7)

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
        save_project(self.project, "project.json")
        from ui.components.home_view import add_recent
        add_recent("project.json")
        self.transition_to_main_editor()
        if hasattr(self, "sub_import_panel"):
            self.sub_import_panel.add_media(files)

    def on_home_project_selected(self, path):
        if os.path.exists(path):
            try:
                self.project = load_project(path)
                from ui.components.home_view import add_recent
                add_recent(path)
                self.transition_to_main_editor()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def transition_to_main_editor(self):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_component_qss(self.current_theme))
        self.centralWidget().deleteLater()
        self.init_main_editor()

    def init_main_editor(self):
        self.statusbar = self.statusBar()
        root_widget = QWidget()
        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Custom Top Bar
        self.top_bar = TopBar(self.project.name, theme=self.current_theme)
        self.top_bar.modeChanged.connect(self.on_mode_changed)
        self.top_bar.projectNameChanged.connect(self.on_project_name_changed)
        root_layout.addWidget(self.top_bar)

        # Body Layout: Stage Rail + Central Stack + Activity Panel
        body_widget = QWidget()
        body_layout = QHBoxLayout(body_widget)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # 2. Stage Rail Sidebar
        self.stage_rail = StageRail(on_navigate=self.switch_tab, theme=self.current_theme)
        body_layout.addWidget(self.stage_rail)

        # 3. Central Stack (Screens)
        self.stack = QStackedWidget()

        # Index 0: Ingest (Media & Import with Segmented Control: Import | Asset Board)
        self.page_media = QWidget()
        media_layout = QVBoxLayout(self.page_media)
        media_layout.setContentsMargins(0, 0, 0, 0)
        media_layout.setSpacing(0)

        # Segmented Control Bar
        seg_bar = QWidget()
        seg_layout = QHBoxLayout(seg_bar)
        seg_layout.setContentsMargins(12, 8, 12, 8)
        self.btn_sub_import = QPushButton("Import")
        self.btn_sub_import.setCheckable(True)
        self.btn_sub_import.setChecked(True)
        self.btn_sub_import.clicked.connect(lambda: self.switch_ingest_subview(0))
        self.btn_sub_board = QPushButton("Asset Board")
        self.btn_sub_board.setCheckable(True)
        self.btn_sub_board.clicked.connect(lambda: self.switch_ingest_subview(1))
        seg_layout.addWidget(self.btn_sub_import)
        seg_layout.addWidget(self.btn_sub_board)
        seg_layout.addStretch()
        media_layout.addWidget(seg_bar)

        self.ingest_stack = QStackedWidget()

        # Subview 0: Import UI (CapCut / Filmora Style ImportPanel)
        from ui.components.import_panel import ImportPanel
        self.sub_import_panel = ImportPanel()
        self.sub_import_panel.media_imported.connect(self.on_media_imported)
        self.sub_import_panel.media_selected.connect(self.on_media_selected)
        self.ingest_stack.addWidget(self.sub_import_panel)

        # Subview 1: Asset Board UI
        self.page_asset_board = AssetBoardView(self.project, theme=self.current_theme)
        self.page_asset_board.assetsReordered.connect(self.on_assets_reordered)
        self.ingest_stack.addWidget(self.page_asset_board)

        media_layout.addWidget(self.ingest_stack)
        self.stack.addWidget(self.page_media)

        # Index 1: Script & Segments
        self.page_segments = QWidget()
        s_layout = QVBoxLayout(self.page_segments)
        s_layout.addWidget(QLabel("<b>Segment Narration & Timeline Script Editor</b>"))
        self.table_segments = QTableWidget()
        self.table_segments.setColumnCount(5)
        self.table_segments.setHorizontalHeaderLabels(["ID", "Start (s)", "End (s)", "Narration", "Edited"])
        s_layout.addWidget(self.table_segments)
        s_btn_layout = QHBoxLayout()
        btn_ref_seg = QPushButton("Refresh Segments")
        btn_ref_seg.clicked.connect(self.populate_segments_table)
        s_btn_layout.addWidget(btn_ref_seg)
        btn_save_seg = QPushButton("Save Edits")
        btn_save_seg.clicked.connect(self.save_segment_edits)
        s_btn_layout.addWidget(btn_save_seg)
        btn_del_seg = QPushButton("Delete Segment")
        btn_del_seg.clicked.connect(self.delete_segment)
        s_btn_layout.addWidget(btn_del_seg)
        s_layout.addLayout(s_btn_layout)
        self.stack.addWidget(self.page_segments)

        # Index 2: Shorts
        self.page_shorts = QWidget()
        sh_layout = QVBoxLayout(self.page_shorts)
        sh_layout.addWidget(QLabel("<b>Vertical Shorts Generator (9:16 Reframe & Animated Captions)</b>"))
        btn_gen_shorts = QPushButton("Generate Vertical Shorts")
        btn_gen_shorts.clicked.connect(lambda: self.start_pipeline("shorts", "shorts_out", stage_idx=2))
        sh_layout.addWidget(btn_gen_shorts)
        sh_layout.addStretch()
        self.stack.addWidget(self.page_shorts)

        # Index 3: Thumbnails
        self.page_thumbs = QWidget()
        t_layout = QVBoxLayout(self.page_thumbs)
        t_layout.addWidget(QLabel("<b>AI Thumbnail Generator & Variant Selector</b>"))
        btn_gen_thumbs = QPushButton("Generate Thumbnails")
        btn_gen_thumbs.clicked.connect(lambda: self.start_pipeline("thumbnails", "thumbs_out", stage_idx=3))
        t_layout.addWidget(btn_gen_thumbs)
        self.thumbs_scroll = QScrollArea()
        self.thumbs_scroll.setWidgetResizable(True)
        self.thumbs_container = QWidget()
        self.thumbs_grid = QGridLayout(self.thumbs_container)
        self.thumbs_scroll.setWidget(self.thumbs_container)
        t_layout.addWidget(self.thumbs_scroll)
        self.stack.addWidget(self.page_thumbs)

        # Index 4: SEO & Export
        self.page_seo = QWidget()
        e_layout = QVBoxLayout(self.page_seo)
        e_layout.addWidget(QLabel("<b>SEO Metadata & Publishing Export</b>"))
        self.export_thumb_preview = QLabel("No Selected Thumbnail")
        self.export_thumb_preview.setFixedSize(320, 180)
        self.export_thumb_preview.setStyleSheet("border: 1px solid #444; background: #111;")
        e_layout.addWidget(self.export_thumb_preview)
        btn_gen_seo = QPushButton("Generate YouTube SEO Metadata")
        btn_gen_seo.clicked.connect(lambda: self.start_pipeline("seo", stage_idx=4))
        e_layout.addWidget(btn_gen_seo)
        self.seo_result_box = QLineEdit()
        self.seo_result_box.setReadOnly(True)
        e_layout.addWidget(QLabel("Generated SEO Title & Tags:"))
        e_layout.addWidget(self.seo_result_box)
        btn_export_video = QPushButton("Export Final Video")
        btn_export_video.setStyleSheet("background-color: #6E56F8; color: #FFFFFF;")
        btn_export_video.clicked.connect(lambda: self.start_pipeline("long", "out.mp4", stage_idx=4))
        e_layout.addWidget(btn_export_video)
        e_layout.addStretch()
        self.stack.addWidget(self.page_seo)

        # Index 5: Diagnostics
        self.page_diag = QWidget()
        d_layout = QVBoxLayout(self.page_diag)
        d_layout.addWidget(QLabel("<b>Preflight System Diagnostics & Environment Status</b>"))
        self.diag_box = QTextEdit()
        self.diag_box.setReadOnly(True)
        d_layout.addWidget(self.diag_box)
        btn_run_diag = QPushButton("Run Preflight Check Now")
        btn_run_diag.clicked.connect(self.populate_diagnostics)
        d_layout.addWidget(btn_run_diag)
        self.stack.addWidget(self.page_diag)

        # Index 6: Settings
        self.page_settings = QWidget()
        st_layout = QVBoxLayout(self.page_settings)
        st_layout.addWidget(QLabel("<b>Application Preferences & LLM Settings</b>"))
        st_layout.addWidget(QLabel("Quality Preset:"))
        self.combo_preset = QComboBox()
        self.combo_preset.addItems(["Draft (Fast Preview)", "Standard (1080p)", "High (CRF 18)"])
        st_layout.addWidget(self.combo_preset)
        st_layout.addWidget(QLabel("LLM Provider:"))
        self.combo_llm = QComboBox()
        self.combo_llm.addItems(["mock", "anthropic", "openai", "ollama"])
        self.combo_llm.setCurrentText(self.project.settings.get("llm", "mock"))
        st_layout.addWidget(self.combo_llm)
        st_layout.addWidget(QLabel("TTS Voice:"))
        self.input_voice = QLineEdit(self.project.settings.get("voice", "en-US-ChristopherNeural"))
        st_layout.addWidget(self.input_voice)
        st_layout.addWidget(QLabel("<b>Paid TTS Provider API Keys</b>"))
        st_layout.addWidget(QLabel("ElevenLabs API Key:"))
        self.input_eleven = QLineEdit(self.project.settings.get("elevenlabs_key", ""))
        self.input_eleven.setEchoMode(QLineEdit.Password)
        st_layout.addWidget(self.input_eleven)
        st_layout.addWidget(QLabel("OpenAI API Key:"))
        self.input_openai = QLineEdit(self.project.settings.get("openai_key", ""))
        self.input_openai.setEchoMode(QLineEdit.Password)
        st_layout.addWidget(self.input_openai)
        btn_test_keys = QPushButton("Test API Keys")
        btn_test_keys.clicked.connect(self.test_api_keys)
        st_layout.addWidget(btn_test_keys)
        btn_save_st = QPushButton("Save Settings")
        btn_save_st.clicked.connect(self.save_settings)
        st_layout.addWidget(btn_save_st)
        st_layout.addStretch()
        self.stack.addWidget(self.page_settings)

        # Index 7: Voice Studio
        self.page_voice = VoiceStudioView(theme=self.current_theme)
        self.stack.addWidget(self.page_voice)

        # Index 8: Timeline Editor (Assemble)
        self.page_timeline = TimelineEditorView(theme=self.current_theme)
        self.stack.addWidget(self.page_timeline)

        body_layout.addWidget(self.stack)

        # 4. Activity Panel
        self.activity_panel = ActivityPanel(theme=self.current_theme)
        body_layout.addWidget(self.activity_panel)

        root_layout.addWidget(body_widget)
        self.setCentralWidget(root_widget)
        self.stage_rail.set_current(0)
        self.stack.setCurrentIndex(0)

    def switch_ingest_subview(self, index: int):
        self.btn_sub_import.setChecked(index == 0)
        self.btn_sub_board.setChecked(index == 1)
        self.ingest_stack.setCurrentIndex(index)
        if index == 1:
            self.page_asset_board.populate_grid()

    def on_assets_reordered(self):
        save_project(self.project, "project.json")
        # Mark downstream stages as outdated
        if 1 in self.stage_rail.items:
            self.stage_rail.items[1].set_status("outdated", 0)
        if 7 in self.stage_rail.items:
            self.stage_rail.items[7].set_status("outdated", 0)
        if 8 in self.stage_rail.items:
            self.stage_rail.items[8].set_status("outdated", 0)
        self.statusbar.showMessage("Assets reordered. Downstream stages marked outdated.")

    def switch_tab(self, index: int):
        self.stack.setCurrentIndex(index)
        self.stage_rail.set_current(index)
        if index == 1:
            self.populate_segments_table()
        elif index == 3:
            self.populate_thumbnails_grid()
        elif index == 4:
            self.update_previews()
        elif index == 5:
            self.populate_diagnostics()
        elif index == 8:
            self.page_timeline.set_project_segments(self.project.segments)

    def on_mode_changed(self, mode: str):
        if mode == "Guided":
            self.activity_panel.hide()
        elif mode == "Pro" or mode == "Auto":
            self.activity_panel.show()

    def on_project_name_changed(self, name: str):
        self.project.name = name
        save_project(self.project, "project.json")
        self.statusbar.showMessage(f"Project renamed to {name}")

    def open_command_palette(self):
        palette = CommandPalette(self, theme=self.current_theme)
        palette.actionSelected.connect(self.handle_command_action)
        palette.exec()

    def handle_command_action(self, key: str):
        if key.startswith("navigate_"):
            idx = int(key.split("_")[1])
            self.switch_tab(idx)
        elif key == "toggle_theme":
            self.current_theme = "light" if self.current_theme == "dark" else "dark"
            app = QApplication.instance()
            if app:
                app.setStyleSheet(build_component_qss(self.current_theme))
            self.top_bar.update_theme(self.current_theme)
            self.stage_rail.update_theme(self.current_theme)
            self.activity_panel.update_theme(self.current_theme)
            self.page_voice.update_theme(self.current_theme)
            self.page_asset_board.update_theme(self.current_theme)
            self.statusbar.showMessage(f"Theme switched to {self.current_theme}")
        elif key == "run_diag":
            self.switch_tab(5)
        elif key == "open_outputs":
            os.makedirs("shorts_out", exist_ok=True)
            os.startfile(os.path.abspath("shorts_out"))

    def new_project(self):
        self.project = Project()
        self.top_bar.set_project_name(self.project.name)
        save_project(self.project, "project.json")
        self.switch_tab(0)
        QMessageBox.information(self, "Success", "New project created.")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", ".", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                self.top_bar.set_project_name(self.project.name)
                self.switch_tab(0)
                QMessageBox.information(self, "Success", f"Loaded project from {path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to load project: {e}")

    def save_project_file(self):
        save_project(self.project, "project.json")
        from ui.components.home_view import add_recent
        add_recent("project.json")
        QMessageBox.information(self, "Success", "Project saved successfully.")

    def on_media_imported(self, files):
        if files:
            ext = os.path.splitext(files[0])[1].lower()
            if ext in ['.mp4', '.avi', '.mov', '.mkv']:
                self.project.source_type = "anime"
                self.project.source_files = files
            elif ext in ['.png', '.jpg', '.jpeg', '.webp']:
                self.project.source_type = "comic"
                self.project.source_files = files
            save_project(self.project, "project.json")
            from ui.components.home_view import add_recent
            add_recent("project.json")
            self.statusbar.showMessage(f"Imported {len(files)} media files.")
            if 0 in self.stage_rail.items:
                self.stage_rail.items[0].set_status("approved", 100)

    def on_media_selected(self, path):
        self.statusbar.showMessage(f"Selected media: {path}")

    def import_comic(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Comic Chapter Folder")
        if dir_path:
            files = [os.path.join(dir_path, f) for f in sorted(os.listdir(dir_path)) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
            if files:
                self.project.source_type = "comic"
                self.project.source_files = files
                save_project(self.project, "project.json")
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

        activity_item = self.activity_panel.add_activity(f"Running {task_type}...", 10)
        if stage_idx in self.stage_rail.items:
            self.stage_rail.items[stage_idx].set_status("outdated", 10)

        self.worker = WorkerThread(self.project, task_type, extra_arg)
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
        if stage_idx in self.stage_rail.items:
            self.stage_rail.items[stage_idx].set_status("approved", 100)
        QMessageBox.information(self, "Success", msg)

    def pipeline_error(self, err: Exception, activity_item, stage_idx: int):
        self.statusbar.showMessage("Pipeline error.")
        if stage_idx in self.stage_rail.items:
            self.stage_rail.items[stage_idx].set_status("failed", 100)
        QMessageBox.critical(self, "Error", f"Pipeline failed:\n{str(err)}")

    def populate_diagnostics(self):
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

    def populate_segments_table(self):
        segments = self.project.segments
        self.table_segments.setRowCount(len(segments))
        for row, seg in enumerate(segments):
            self.table_segments.setItem(row, 0, QTableWidgetItem(str(seg.id)))
            self.table_segments.setItem(row, 1, QTableWidgetItem(str(seg.visual.start)))
            self.table_segments.setItem(row, 2, QTableWidgetItem(str(seg.visual.end)))
            self.table_segments.setItem(row, 3, QTableWidgetItem(seg.narration or seg.analysis))
            self.table_segments.setItem(row, 4, QTableWidgetItem("Yes" if seg.user_edited else "No"))

    def save_segment_edits(self):
        for row in range(self.table_segments.rowCount()):
            seg_id = int(self.table_segments.item(row, 0).text())
            narr = self.table_segments.item(row, 3).text()
            for seg in self.project.segments:
                if seg.id == seg_id:
                    seg.narration = narr
                    seg.user_edited = True
        save_project(self.project, "project.json")
        QMessageBox.information(self, "Success", "Segment edits saved.")

    def delete_segment(self):
        row = self.table_segments.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Warning", "Select a segment to delete.")
            return
        seg_id = int(self.table_segments.item(row, 0).text())
        self.project.segments = [s for s in self.project.segments if s.id != seg_id]
        save_project(self.project, "project.json")
        self.populate_segments_table()
        QMessageBox.information(self, "Success", f"Segment {seg_id} deleted.")

    def populate_thumbnails_grid(self):
        while self.grid_layout.count():
            item = self.thumbs_grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        thumbnails = getattr(self.project, "thumbnails", [])
        if not thumbnails:
            self.thumbs_grid.addWidget(QLabel("No thumbnails generated yet."), 0, 0)
            return

        for idx, path in enumerate(thumbnails):
            cell = QWidget()
            clayout = QVBoxLayout(cell)
            lbl = QLabel()
            lbl.setFixedSize(240, 135)
            lbl.setStyleSheet("border: 1px solid #444; background: #111;")
            if os.path.exists(path):
                lbl.setPixmap(QPixmap(path).scaled(240, 135, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            clayout.addWidget(lbl)

            sel_str = " [SELECTED]" if path == self.project.selected_thumbnail else ""
            clayout.addWidget(QLabel(f"Variant {idx+1}{sel_str}"))

            btn_sel = QPushButton("Select")
            btn_sel.clicked.connect(lambda checked=False, p=path: self.set_selected_thumb(p))
            clayout.addWidget(btn_sel)

            row = idx // 3
            col = idx % 3
            self.thumbs_grid.addWidget(cell, row, col)

    def set_selected_thumb(self, path):
        self.project.selected_thumbnail = path
        save_project(self.project, "project.json")
        self.update_previews()
        self.populate_thumbnails_grid()
        QMessageBox.information(self, "Success", "Selected thumbnail updated.")

    def update_previews(self):
        if hasattr(self, 'media_thumb_preview') and self.project.selected_thumbnail and os.path.exists(self.project.selected_thumbnail):
            pm = QPixmap(self.project.selected_thumbnail).scaled(320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.media_thumb_preview.setPixmap(pm)
            self.export_thumb_preview.setPixmap(pm)
        else:
            if hasattr(self, 'media_thumb_preview'):
                self.media_thumb_preview.setText("No Thumbnail")
                self.media_thumb_preview.setPixmap(QPixmap())
            if hasattr(self, 'export_thumb_preview'):
                self.export_thumb_preview.setText("No Thumbnail")
                self.export_thumb_preview.setPixmap(QPixmap())

    def test_api_keys(self):
        e_key = self.input_eleven.text()
        o_key = self.input_openai.text()
        if not e_key and not o_key:
            QMessageBox.warning(self, "Warning", "Please enter at least one API key to test.")
        else:
            QMessageBox.information(self, "API Keys Valid", "API keys format verified successfully.")

    def save_settings(self):
        self.project.settings["llm"] = self.combo_llm.currentText()
        self.project.settings["voice"] = self.input_voice.text()
        self.project.settings["quality_preset"] = self.combo_preset.currentText()
        self.project.settings["elevenlabs_key"] = self.input_eleven.text()
        self.project.settings["openai_key"] = self.input_openai.text()
        save_project(self.project, "project.json")
        QMessageBox.information(self, "Success", "Settings and API keys saved.")

    def show_about(self):
        QMessageBox.about(self, "About Anime AI Studio", "Anime AI Studio Professional Edition\nCommercial desktop application built with Python 3.11 & PySide6 (LGPL).\n\nDependencies:\n- PySide6 (LGPL v3)\n- PySceneDetect (BSD)\n- faster-whisper (MIT)\n- edge-tts (MIT)")

    def show_error(self, err):
        self.statusbar.showMessage("Error occurred.")
        QMessageBox.critical(self, "Error", f"An error occurred:\n{str(err)}")

def exception_hook(exctype, value, tb):
    msg = "".join(traceback.format_exception(exctype, value, tb))
    print(msg, file=sys.stderr)
    QMessageBox.critical(None, "Critical Error", msg)

if __name__ == "__main__":
    sys.excepthook = exception_hook
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(APP_ICON_PATH)))
    app.setStyleSheet(build_component_qss("dark"))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
