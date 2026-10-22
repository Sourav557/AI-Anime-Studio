"""Anime AI Studio: Professional Edition with Diagnostics, Job Queue, and Caching."""
import sys
import os
import traceback
import asyncio
import zipfile
import json
from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QPixmap, QAction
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

DARK_THEME_QSS = """
QMainWindow {
    background-color: #121212;
    color: #e0e0e0;
}
QWidget {
    background-color: #1e1e1e;
    color: #e0e0e0;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 13px;
}
QListWidget, QTableWidget, QComboBox, QLineEdit, QTextEdit {
    background-color: #252526;
    border: 1px solid #333333;
    color: #ffffff;
    border-radius: 4px;
    padding: 4px;
}
QListWidget::item:selected, QTableWidget::item:selected {
    background-color: #007acc;
    color: #ffffff;
}
QPushButton {
    background-color: #0e639c;
    color: #ffffff;
    border: none;
    padding: 6px 14px;
    border-radius: 4px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1177bb;
}
QPushButton:pressed {
    background-color: #094771;
}
QLabel {
    color: #cccccc;
    background-color: transparent;
}
QProgressBar {
    border: 1px solid #333333;
    border-radius: 4px;
    text-align: center;
    color: white;
    background-color: #252526;
}
QProgressBar::chunk {
    background-color: #0e639c;
    border-radius: 3px;
}
QToolBar {
    background-color: #181818;
    border-bottom: 1px solid #333333;
    spacing: 6px;
    padding: 4px;
}
QStatusBar {
    background-color: #007acc;
    color: white;
    font-weight: bold;
}
"""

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
        self.setWindowTitle("Anime AI Studio - Professional Edition")
        self.setMinimumSize(1280, 720)
        self.resize(1280, 720)

        self.project = Project()
        if os.path.exists("project.json"):
            try:
                self.project = load_project("project.json")
            except Exception:
                pass

        self.worker = None
        self.job_queue = JobQueue(max_workers=2)
        self.init_ui()

    def init_ui(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("File")

        act_new = QAction("New Project", self)
        act_new.triggered.connect(self.new_project)
        file_menu.addAction(act_new)

        act_open = QAction("Open Project...", self)
        act_open.triggered.connect(self.open_project)
        file_menu.addAction(act_open)

        act_save = QAction("Save Project", self)
        act_save.triggered.connect(self.save_project_file)
        file_menu.addAction(act_save)

        tools_menu = menubar.addMenu("Tools")
        act_diag = QAction("Run Preflight Diagnostics", self)
        act_diag.triggered.connect(self.populate_diagnostics)
        tools_menu.addAction(act_diag)

        act_bundle = QAction("Export Diagnostics Bundle", self)
        act_bundle.triggered.connect(self.export_diagnostics_bundle)
        tools_menu.addAction(act_bundle)

        help_menu = menubar.addMenu("Help")
        act_about = QAction("About / Licenses", self)
        act_about.triggered.connect(self.show_about)
        help_menu.addAction(act_about)

        toolbar = QToolBar("Main Toolbar", self)
        self.addToolBar(toolbar)

        btn_tb_new = QPushButton("New")
        btn_tb_new.clicked.connect(self.new_project)
        toolbar.addWidget(btn_tb_new)

        btn_tb_open = QPushButton("Open")
        btn_tb_open.clicked.connect(self.open_project)
        toolbar.addWidget(btn_tb_open)

        toolbar.addSeparator()
        self.lbl_proj_title = QLabel(f"  Project: {self.project.name}  ")
        toolbar.addWidget(self.lbl_proj_title)

        toolbar.addSeparator()
        btn_tb_export = QPushButton("Export Video")
        btn_tb_export.setStyleSheet("background-color: #2b579a;")
        btn_tb_export.clicked.connect(lambda: self.start_pipeline("long", "out.mp4"))
        toolbar.addWidget(btn_tb_export)

        central_widget = QWidget()
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.addItems(["Media & Import", "Script & Segments", "Shorts", "Thumbnails", "SEO & Export", "Diagnostics", "Settings"])
        self.sidebar.setFixedWidth(180)
        self.sidebar.currentRowChanged.connect(self.switch_tab)
        main_layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()

        # Tab 0: Media & Import
        self.page_media = QWidget()
        m_layout = QVBoxLayout(self.page_media)
        m_layout.addWidget(QLabel("<b>Project Media Assets & Ingestion</b>"))
        self.btn_import_video = QPushButton("Import Video File (Anime Recap)")
        self.btn_import_video.clicked.connect(self.import_video)
        m_layout.addWidget(self.btn_import_video)

        self.btn_import_comic = QPushButton("Import Comic Folder (Webtoon Recap)")
        self.btn_import_comic.clicked.connect(self.import_comic)
        m_layout.addWidget(self.btn_import_comic)

        m_layout.addWidget(QLabel("Selected Thumbnail Preview:"))
        self.media_thumb_preview = QLabel("No Thumbnail")
        self.media_thumb_preview.setFixedSize(320, 180)
        self.media_thumb_preview.setStyleSheet("border: 1px solid #444; background: #111;")
        self.media_thumb_preview.setAlignment(Qt.AlignCenter)
        m_layout.addWidget(self.media_thumb_preview)
        m_layout.addStretch()
        self.stack.addWidget(self.page_media)

        # Tab 1: Script & Segments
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

        # Tab 2: Shorts
        self.page_shorts = QWidget()
        sh_layout = QVBoxLayout(self.page_shorts)
        sh_layout.addWidget(QLabel("<b>Vertical Shorts Generator (9:16 Reframe & Animated Captions)</b>"))
        btn_gen_shorts = QPushButton("Generate Vertical Shorts")
        btn_gen_shorts.clicked.connect(lambda: self.start_pipeline("shorts", "shorts_out"))
        sh_layout.addWidget(btn_gen_shorts)
        sh_layout.addStretch()
        self.stack.addWidget(self.page_shorts)

        # Tab 3: Thumbnails
        self.page_thumbs = QWidget()
        t_layout = QVBoxLayout(self.page_thumbs)
        t_layout.addWidget(QLabel("<b>AI Thumbnail Generator & Variant Selector</b>"))
        btn_gen_thumbs = QPushButton("Generate Thumbnails")
        btn_gen_thumbs.clicked.connect(lambda: self.start_pipeline("thumbnails", "thumbs_out"))
        t_layout.addWidget(btn_gen_thumbs)

        self.thumbs_scroll = QScrollArea()
        self.thumbs_scroll.setWidgetResizable(True)
        self.thumbs_container = QWidget()
        self.thumbs_grid = QGridLayout(self.thumbs_container)
        self.thumbs_scroll.setWidget(self.thumbs_container)
        t_layout.addWidget(self.thumbs_scroll)
        self.stack.addWidget(self.page_thumbs)

        # Tab 4: SEO & Export
        self.page_seo = QWidget()
        e_layout = QVBoxLayout(self.page_seo)
        e_layout.addWidget(QLabel("<b>SEO Metadata & Publishing Export</b>"))

        self.export_thumb_preview = QLabel("No Selected Thumbnail")
        self.export_thumb_preview.setFixedSize(320, 180)
        self.export_thumb_preview.setStyleSheet("border: 1px solid #444; background: #111;")
        e_layout.addWidget(self.export_thumb_preview)

        btn_gen_seo = QPushButton("Generate YouTube SEO Metadata")
        btn_gen_seo.clicked.connect(lambda: self.start_pipeline("seo"))
        e_layout.addWidget(btn_gen_seo)

        self.seo_result_box = QLineEdit()
        self.seo_result_box.setReadOnly(True)
        e_layout.addWidget(QLabel("Generated SEO Title & Tags:"))
        e_layout.addWidget(self.seo_result_box)
        e_layout.addStretch()
        self.stack.addWidget(self.page_seo)

        # Tab 5: Diagnostics Screen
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

        # Tab 6: Settings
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

        btn_save_st = QPushButton("Save Settings")
        btn_save_st.clicked.connect(self.save_settings)
        st_layout.addWidget(btn_save_st)
        st_layout.addStretch()
        self.stack.addWidget(self.page_settings)

        main_layout.addWidget(self.stack)
        self.setCentralWidget(central_widget)

        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(200)
        self.progress_bar.setValue(0)
        self.statusbar.addPermanentWidget(self.progress_bar)
        self.statusbar.showMessage("Ready")

        self.update_previews()

    def switch_tab(self, index):
        if index == 1:
            self.populate_segments_table()
        elif index == 3:
            self.populate_thumbnails_grid()
        elif index == 4:
            self.update_previews()
        elif index == 5:
            self.populate_diagnostics()
        self.stack.setCurrentIndex(index)

    def populate_diagnostics(self):
        res = run_preflight_checks()
        text = (
            f"FFmpeg Installed: {res['ffmpeg']}\n"
            f"FFprobe Installed: {res['ffprobe']}\n"
            f"Video Encoder: {res['video_encoder']}\n"
            f"Disk Free Space: {res['disk_space_gb']} GB (OK: {res['disk_ok']})\n"
            f"Anthropic API Key Set: {res['anthropic_key_set']}\n"
            f"OpenAI API Key Set: {res['openai_key_set']}\n"
            f"Overall Status: {'PASSED' if res['all_passed'] else 'WARNING/FAILED'}\n"
        )
        self.diag_box.setText(text)

    def export_diagnostics_bundle(self):
        dest, _ = QFileDialog.getSaveFileName(self, "Export Diagnostics Bundle", "diagnostics_bundle.zip", "ZIP Files (*.zip)")
        if dest:
            try:
                with zipfile.ZipFile(dest, 'w') as zf:
                    if os.path.exists("project.json"):
                        # Strip sensitive data if any
                        with open("project.json", "r", encoding="utf-8") as f:
                            pdata = json.load(f)
                        pdata["settings"].pop("api_key", None)
                        temp_clean_proj = "clean_project.json"
                        with open(temp_clean_proj, "w", encoding="utf-8") as f:
                            json.dump(pdata, f, indent=2)
                        zf.write(temp_clean_proj, "project.json")
                        os.remove(temp_clean_proj)
                    if os.path.exists("logs/app.log"):
                        zf.write("log/app.log", "app.log")
                QMessageBox.information(self, "Success", f"Diagnostics bundle exported to {dest}")
            except Exception as e:
                self.show_error(e)

    def new_project(self):
        self.project = Project(name="professional_project")
        save_project(self.project, "project.json")
        self.lbl_proj_title.setText(f"  Project: {self.project.name}  ")
        self.update_previews()
        QMessageBox.information(self, "Success", "New project initialized successfully.")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", "", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                self.lbl_proj_title.setText(f"  Project: {self.project.name}  ")
                self.update_previews()
                QMessageBox.information(self, "Success", f"Opened project: {self.project.name}")
            except Exception as e:
                self.show_error(e)

    def save_project_file(self):
        try:
            save_project(self.project, "project.json")
            QMessageBox.information(self, "Success", "Project saved successfully to project.json")
        except Exception as e:
            self.show_error(e)

    def import_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Video", "", "Video Files (*.mp4 *.mkv *.avi)")
        if path:
            self.project.source_files = [path]
            self.project.source_type = "anime"
            self.progress_bar.setValue(0)
            self.statusbar.showMessage("Ingesting video...")
            segments_data = ingest_video(path)
            from core.project import Segment, Visual, Dialogue, Audio
            self.project.segments = []
            for s in segments_data:
                v = Visual(**s["visual"])
                d = [Dialogue(**dg) for dg in s["dialogue"]]
                a = Audio(**s["audio"])
                seg = Segment(id=s["id"], visual=v, dialogue=d, analysis=s["analysis"], narration=s["narration"], word_budget=s["word_budget"], audio=a, characters=s["characters"], hook_score=s["hook_score"], user_edited=s["user_edited"])
                self.project.add_segment(seg)
            save_project(self.project, "project.json")
            self.statusbar.showMessage("Video ingested successfully.")
            QMessageBox.information(self, "Success", f"Video imported with {len(self.project.segments)} segments.")

    def import_comic(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Comic Folder")
        if dir_path:
            self.project.source_files = [dir_path]
            self.project.source_type = "comic"
            from core.ingest_comic import ingest_comic_folder
            try:
                segments_data = ingest_comic_folder(dir_path)
                from core.project import Segment, Visual, Dialogue, Audio
                self.project.segments = []
                for s in segments_data:
                    v = Visual(**s["visual"])
                    d = [Dialogue(**dg) for dg in s["dialogue"]]
                    a = Audio(**s["audio"])
                    seg = Segment(id=s["id"], visual=v, dialogue=d, analysis=s["analysis"], narration=s["narration"], word_budget=s["word_budget"], audio=a, characters=s["characters"], hook_score=s["hook_score"], user_edited=s["user_edited"])
                    self.project.add_segment(seg)
                save_project(self.project, "project.json")
                self.statusbar.showMessage("Comic imported successfully.")
                QMessageBox.information(self, "Success", f"Comic imported with {len(self.project.segments)} panels.")
            except Exception as e:
                self.show_error(e)

    def start_pipeline(self, task_type, extra_arg=None):
        if task_type != "seo" and not self.project.segments:
            QMessageBox.warning(self, "Warning", "Please import a video or comic first.")
            return

        self.progress_bar.setValue(0)
        self.statusbar.showMessage(f"Running {task_type} task...")
        self.worker = WorkerThread(self.project, task_type, extra_arg)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.show_error)
        self.worker.start()

    def on_worker_finished(self, msg):
        self.progress_bar.setValue(100)
        self.statusbar.showMessage("Ready")
        if "Thumbnails generated" in msg:
            self.populate_thumbnails_grid()
            self.update_previews()
        elif "SEO Generated:" in msg:
            self.seo_result_box.setText(msg)
        QMessageBox.information(self, "Success", msg)

    def populate_segments_table(self):
        self.table_segments.setRowCount(len(self.project.segments))
        for row, seg in enumerate(self.project.segments):
            self.table_segments.setItem(row, 0, QTableWidgetItem(str(seg.id)))
            self.table_segments.setItem(row, 1, QTableWidgetItem(str(seg.visual.start)))
            self.table_segments.setItem(row, 2, QTableWidgetItem(str(seg.visual.end)))
            self.table_segments.setItem(row, 3, QTableWidgetItem(seg.narration))
            self.table_segments.setItem(row, 4, QTableWidgetItem("Yes" if seg.user_edited else "No"))

    def save_segment_edits(self):
        for row in range(self.table_segments.rowCount()):
            seg_id_item = self.table_segments.item(row, 0)
            if not seg_id_item:
                continue
            seg_id = int(seg_id_item.text())
            new_narration = self.table_segments.item(row, 3).text()
            seg = self.project.get_segment(seg_id)
            if seg and seg.narration != new_narration:
                seg.narration = new_narration
                seg.user_edited = True
        save_project(self.project, "project.json")
        self.populate_segments_table()
        QMessageBox.information(self, "Success", "Segment edits saved.")

    def delete_segment(self):
        selected = self.table_segments.selectionModel().selectedRows()
        if not selected:
            QMessageBox.warning(self, "Warning", "Select a segment to delete.")
            return
        row = selected[0].row()
        seg_id = int(self.table_segments.item(row, 0).text())
        self.project.segments = [s for s in self.project.segments if s.id != seg_id]
        save_project(self.project, "project.json")
        self.populate_segments_table()
        QMessageBox.information(self, "Success", f"Segment {seg_id} deleted.")

    def populate_thumbnails_grid(self):
        while self.thumbs_grid.count():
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
        if self.project.selected_thumbnail and os.path.exists(self.project.selected_thumbnail):
            pm = QPixmap(self.project.selected_thumbnail).scaled(320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.media_thumb_preview.setPixmap(pm)
            self.export_thumb_preview.setPixmap(pm)
        else:
            self.media_thumb_preview.setText("No Thumbnail")
            self.media_thumb_preview.setPixmap(QPixmap())
            self.export_thumb_preview.setText("No Thumbnail")
            self.export_thumb_preview.setPixmap(QPixmap())

    def save_settings(self):
        self.project.settings["llm"] = self.combo_llm.currentText()
        self.project.settings["voice"] = self.input_voice.text()
        self.project.settings["quality_preset"] = self.combo_preset.currentText()
        save_project(self.project, "project.json")
        QMessageBox.information(self, "Success", "Settings saved.")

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
    app.setStyleSheet(DARK_THEME_QSS)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
