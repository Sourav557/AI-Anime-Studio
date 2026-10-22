"""Anime AI Studio: Fully functional GUI with thumbnail persistence, preview grid, export, and selection."""
import sys
import os
import traceback
import asyncio
from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QStackedWidget, QLabel, QPushButton, QFileDialog,
    QMessageBox, QProgressBar, QTableWidget, QTableWidgetItem, QLineEdit, QComboBox,
    QGridLayout, QScrollArea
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
from core.jobs import JobRunner

DARK_QSS = """
QMainWindow {
    background-color: #1e1e1e;
    color: #ffffff;
}
QWidget {
    background-color: #1e1e1e;
    color: #ffffff;
    font-family: Arial;
    font-size: 14px;
}
QListWidget, QTableWidget, QComboBox {
    background-color: #252526;
    border: 1px solid #333333;
    color: #ffffff;
    gridline-color: #333333;
}
QListWidget::item:selected, QTableWidget::item:selected {
    background-color: #007acc;
}
QPushButton {
    background-color: #0e639c;
    color: #ffffff;
    border: none;
    padding: 8px 16px;
    border-radius: 4px;
}
QPushButton:hover {
    background-color: #1177bb;
}
QLabel {
    color: #cccccc;
}
QProgressBar {
    border: 1px solid #333333;
    border-radius: 4px;
    text-align: center;
    color: white;
}
QProgressBar::chunk {
    background-color: #0e639c;
}
QLineEdit, QComboBox {
    background-color: #3c3c3c;
    color: white;
    border: 1px solid #555555;
    padding: 4px;
}
"""

class PipelineWorker(QThread):
    progress = Signal(float)
    finished = Signal(str)
    error = Signal(Exception)

    def __init__(self, project, task_type="long", extra_arg=None):
        super().__init__()
        self.project = project
        self.task_type = task_type
        self.extra_arg = extra_arg
        self.runner = JobRunner()

    def run(self):
        try:
            def prog(p):
                self.progress.emit(p)

            if self.task_type == "long":
                prog(10.0)
                if self.project.source_files:
                    video_path = self.project.source_files[0]
                    if os.path.exists(video_path) and self.project.source_type == "anime":
                        dialogues = transcribe_video(video_path)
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
                self.finished.emit(f"Long video rendered to {out_path}")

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
                # Store relative paths in project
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

    def cancel(self):
        self.runner.cancel()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Anime AI Studio")
        self.resize(1024, 768)
        self.project = Project()
        if os.path.exists("project.json"):
            try:
                self.project = load_project("project.json")
            except Exception:
                pass
        self.pipeline_worker = None

        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        main_layout = QHBoxLayout(central_widget)

        self.sidebar = QListWidget()
        self.sidebar.addItems(["Project & Import", "Segments", "Shorts", "Thumbnails", "Export", "Settings"])
        self.sidebar.setFixedWidth(200)
        self.sidebar.currentRowChanged.connect(self.switch_page)
        main_layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()

        # Page 0: Project & Import
        self.page_project = QWidget()
        proj_layout = QVBoxLayout(self.page_project)
        self.proj_label = QLabel(f"Loaded project: {self.project.name} ({len(self.project.segments)} segments)")
        proj_layout.addWidget(self.proj_label)

        self.selected_thumb_preview = QLabel("No Selected Thumbnail")
        self.selected_thumb_preview.setFixedSize(320, 180)
        self.selected_thumb_preview.setStyleSheet("border: 1px solid #555; background: #222;")
        self.selected_thumb_preview.setAlignment(Qt.AlignCenter)
        proj_layout.addWidget(QLabel("Selected Thumbnail Preview:"))
        proj_layout.addWidget(self.selected_thumb_preview)
        self.update_project_thumb_preview()

        self.btn_new = QPushButton("New Project")
        self.btn_new.clicked.connect(self.new_project)
        proj_layout.addWidget(self.btn_new)

        self.btn_open = QPushButton("Open Project")
        self.btn_open.clicked.connect(self.open_project)
        proj_layout.addWidget(self.btn_open)

        self.btn_import_video = QPushButton("Import Video File")
        self.btn_import_video.clicked.connect(self.import_video)
        proj_layout.addWidget(self.btn_import_video)

        self.btn_import_comic = QPushButton("Import Comic Folder")
        self.btn_import_comic.clicked.connect(self.import_comic)
        proj_layout.addWidget(self.btn_import_comic)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        proj_layout.addWidget(self.progress_bar)

        self.btn_run_pipeline = QPushButton("Run Full Pipeline (Script -> Voice -> Render)")
        self.btn_run_pipeline.clicked.connect(lambda: self.start_worker("long", "out.mp4"))
        proj_layout.addWidget(self.btn_run_pipeline)

        self.btn_cancel = QPushButton("Cancel Job")
        self.btn_cancel.clicked.connect(self.cancel_job)
        proj_layout.addWidget(self.btn_cancel)

        proj_layout.addStretch()
        self.stack.addWidget(self.page_project)

        # Page 1: Segments Screen
        self.page_segments = QWidget()
        seg_layout = QVBoxLayout(self.page_segments)
        self.table_segments = QTableWidget()
        self.table_segments.setColumnCount(5)
        self.table_segments.setHorizontalHeaderLabels(["ID", "Start (s)", "End (s)", "Narration", "User Edited"])
        seg_layout.addWidget(self.table_segments)

        btn_layout = QHBoxLayout()
        self.btn_refresh_segs = QPushButton("Refresh Segments")
        self.btn_refresh_segs.clicked.connect(self.populate_segments_table)
        btn_layout.addWidget(self.btn_refresh_segs)

        self.btn_save_segs = QPushButton("Save Segment Edits")
        self.btn_save_segs.clicked.connect(self.save_segment_edits)
        btn_layout.addWidget(self.btn_save_segs)

        self.btn_del_seg = QPushButton("Delete Selected Segment")
        self.btn_del_seg.clicked.connect(self.delete_segment)
        btn_layout.addWidget(self.btn_del_seg)

        seg_layout.addLayout(btn_layout)
        self.stack.addWidget(self.page_segments)

        # Page 2: Shorts Screen
        self.page_shorts = QWidget()
        shorts_layout = QVBoxLayout(self.page_shorts)
        shorts_layout.addWidget(QLabel("Vertical Shorts Generator (9:16 Reframe & Captions)"))
        self.btn_gen_shorts = QPushButton("Generate Shorts from Project")
        self.btn_gen_shorts.clicked.connect(lambda: self.start_worker("shorts", "shorts_out"))
        shorts_layout.addWidget(self.btn_gen_shorts)
        shorts_layout.addStretch()
        self.stack.addWidget(self.page_shorts)

        # Page 3: Thumbnails Screen
        self.page_thumbs = QWidget()
        thumbs_layout = QVBoxLayout(self.page_thumbs)
        thumbs_layout.addWidget(QLabel("Thumbnail Generator (AI Best Frame & Composition)"))

        self.btn_gen_thumbs = QPushButton("Generate Thumbnails")
        self.btn_gen_thumbs.clicked.connect(lambda: self.start_worker("thumbnails", "thumbs_out"))
        thumbs_layout.addWidget(self.btn_gen_thumbs)

        self.thumbs_scroll = QScrollArea()
        self.thumbs_scroll.setWidgetResizable(True)
        self.thumbs_container = QWidget()
        self.thumbs_grid = QGridLayout(self.thumbs_container)
        self.thumbs_scroll.setWidget(self.thumbs_container)
        thumbs_layout.addWidget(self.thumbs_scroll)

        thumb_btn_layout = QHBoxLayout()
        self.btn_refresh_thumbs = QPushButton("Refresh Thumbnails View")
        self.btn_refresh_thumbs.clicked.connect(self.populate_thumbnails_grid)
        thumb_btn_layout.addWidget(self.btn_refresh_thumbs)
        thumbs_layout.addLayout(thumb_btn_layout)

        self.stack.addWidget(self.page_thumbs)

        # Page 4: Export & SEO Screen
        self.page_export = QWidget()
        export_layout = QVBoxLayout(self.page_export)
        export_layout.addWidget(QLabel("SEO Metadata & Publishing Export"))

        self.export_thumb_preview = QLabel("No Selected Thumbnail")
        self.export_thumb_preview.setFixedSize(320, 180)
        self.export_thumb_preview.setStyleSheet("border: 1px solid #555; background: #222;")
        self.export_thumb_preview.setAlignment(Qt.AlignCenter)
        export_layout.addWidget(QLabel("Selected Thumbnail for Export:"))
        export_layout.addWidget(self.export_thumb_preview)

        self.btn_gen_seo = QPushButton("Generate SEO Metadata")
        self.btn_gen_seo.clicked.connect(lambda: self.start_worker("seo"))
        export_layout.addWidget(self.btn_gen_seo)

        self.seo_output = QLineEdit()
        self.seo_output.setReadOnly(True)
        export_layout.addWidget(QLabel("SEO Result / Tags:"))
        export_layout.addWidget(self.seo_output)
        export_layout.addStretch()
        self.stack.addWidget(self.page_export)

        # Page 5: Settings Screen
        self.page_settings = QWidget()
        settings_layout = QVBoxLayout(self.page_settings)
        settings_layout.addWidget(QLabel("Application Settings"))

        settings_layout.addWidget(QLabel("LLM Provider:"))
        self.combo_llm = QComboBox()
        self.combo_llm.addItems(["mock", "anthropic", "openai", "ollama"])
        self.combo_llm.setCurrentText(self.project.settings.get("llm", "mock"))
        settings_layout.addWidget(self.combo_llm)

        settings_layout.addWidget(QLabel("TTS Voice:"))
        self.input_voice = QLineEdit(self.project.settings.get("voice", "en-US-ChristopherNeural"))
        settings_layout.addWidget(self.input_voice)

        self.btn_save_settings = QPushButton("Save Settings")
        self.btn_save_settings.clicked.connect(self.save_settings)
        settings_layout.addWidget(self.btn_save_settings)

        settings_layout.addStretch()
        self.stack.addWidget(self.page_settings)

        main_layout.addWidget(self.stack)
        self.setCentralWidget(central_widget)

    def switch_page(self, index):
        if index == 1:
            self.populate_segments_table()
        elif index == 3:
            self.populate_thumbnails_grid()
        elif index == 4:
            self.update_export_thumb_preview()
        self.stack.setCurrentIndex(index)

    def update_project_thumb_preview(self):
        if self.project.selected_thumbnail and os.path.exists(self.project.selected_thumbnail):
            pixmap = QPixmap(self.project.selected_thumbnail).scaled(320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.selected_thumb_preview.setPixmap(pixmap)
        else:
            self.selected_thumb_preview.setText("No Selected Thumbnail")
            self.selected_thumb_preview.setPixmap(QPixmap())

    def update_export_thumb_preview(self):
        if self.project.selected_thumbnail and os.path.exists(self.project.selected_thumbnail):
            pixmap = QPixmap(self.project.selected_thumbnail).scaled(320, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.export_thumb_preview.setPixmap(pixmap)
        else:
            self.export_thumb_preview.setText("No Selected Thumbnail")
            self.export_thumb_preview.setPixmap(QPixmap())

    def populate_thumbnails_grid(self):
        # Clear existing layout items
        while self.thumbs_grid.count():
            item = self.thumbs_grid.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        thumbnails = getattr(self.project, "thumbnails", [])
        if not thumbnails:
            self.thumbs_grid.addWidget(QLabel("No thumbnails generated yet. Click 'Generate Thumbnails' above."), 0, 0)
            return

        for idx, thumb_path in enumerate(thumbnails):
            cell_widget = QWidget()
            cell_layout = QVBoxLayout(cell_widget)

            lbl = QLabel()
            lbl.setFixedSize(240, 135)
            lbl.setStyleSheet("border: 1px solid #555; background: #222;")
            if os.path.exists(thumb_path):
                pixmap = QPixmap(thumb_path).scaled(240, 135, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                lbl.setPixmap(pixmap)
            else:
                lbl.setText("Missing file")
            cell_layout.addWidget(lbl)

            is_selected = (thumb_path == self.project.selected_thumbnail)
            status_text = " [SELECTED]" if is_selected else ""
            cell_layout.addWidget(QLabel(f"Variant {idx+1}{status_text}"))

            btn_select = QPushButton("Set as Selected")
            btn_select.clicked.connect(lambda checked=False, p=thumb_path: self.set_selected_thumbnail(p))
            cell_layout.addWidget(btn_select)

            btn_export = QPushButton("Export / Copy")
            btn_export.clicked.connect(lambda checked=False, p=thumb_path: self.export_thumbnail(p))
            cell_layout.addWidget(btn_export)

            row = idx // 3
            col = idx % 3
            self.thumbs_grid.addWidget(cell_widget, row, col)

    def set_selected_thumbnail(self, path):
        self.project.selected_thumbnail = path
        save_project(self.project, "project.json")
        self.update_project_thumb_preview()
        self.populate_thumbnails_grid()
        QMessageBox.information(self, "Success", f"Selected thumbnail updated to {path}")

    def export_thumbnail(self, path):
        dest, _ = QFileDialog.getSaveFileName(self, "Export Thumbnail", "thumbnail_export.jpg", "JPEG Files (*.jpg);;PNG Files (*.png)")
        if dest:
            try:
                import shutil
                shutil.copy(path, dest)
                # Check size under 2MB
                size_mb = os.path.getsize(dest) / (1024 * 1024)
                QMessageBox.information(self, "Success", f"Thumbnail exported successfully to {dest} ({size_mb:.2f} MB)")
            except Exception as e:
                self.show_error(e)

    def new_project(self):
        self.project = Project(name="new_project")
        save_project(self.project, "project.json")
        self.proj_label.setText("New project created and saved to project.json")
        self.update_project_thumb_preview()
        QMessageBox.information(self, "Success", "New project created!")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", "", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                self.proj_label.setText(f"Loaded project: {self.project.name} ({len(self.project.segments)} segments)")
                self.update_project_thumb_preview()
                QMessageBox.information(self, "Success", f"Loaded project: {self.project.name}")
            except Exception as e:
                self.show_error(e)

    def import_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Video", "", "Video Files (*.mp4 *.mkv *.avi)")
        if path:
            self.project.source_files = [path]
            self.project.source_type = "anime"
            self.progress_bar.setValue(0)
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
            self.proj_label.setText(f"Imported video and detected {len(self.project.segments)} segments.")
            QMessageBox.information(self, "Success", f"Video imported successfully with {len(self.project.segments)} segments!")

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
                self.proj_label.setText(f"Imported comic folder with {len(self.project.segments)} panels.")
                QMessageBox.information(self, "Success", f"Comic imported with {len(self.project.segments)} panels!")
            except Exception as e:
                self.show_error(e)

    def start_worker(self, task_type, extra_arg=None):
        if task_type != "seo" and not self.project.segments:
            QMessageBox.warning(self, "Warning", "Please import a video or comic first.")
            return

        self.progress_bar.setValue(0)
        self.pipeline_worker = PipelineWorker(self.project, task_type, extra_arg)
        self.pipeline_worker.progress.connect(self.progress_bar.setValue)
        self.pipeline_worker.finished.connect(self.on_worker_finished)
        self.pipeline_worker.error.connect(self.show_error)
        self.pipeline_worker.start()

    def cancel_job(self):
        if self.pipeline_worker and self.pipeline_worker.isRunning():
            self.pipeline_worker.cancel()
            self.pipeline_worker.terminate()
            QMessageBox.information(self, "Cancelled", "Job cancelled by user.")

    def on_worker_finished(self, msg):
        self.progress_bar.setValue(100)
        if "Thumbnails generated" in msg:
            self.populate_thumbnails_grid()
            self.update_project_thumb_preview()
        elif "SEO Generated:" in msg:
            self.seo_output.setText(msg)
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
        QMessageBox.information(self, "Success", "Segment edits saved successfully!")

    def delete_segment(self):
        selected_rows = self.table_segments.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, "Warning", "Please select a segment to delete.")
            return

        row = selected_rows[0].row()
        seg_id = int(self.table_segments.item(row, 0).text())
        self.project.segments = [s for s in self.project.segments if s.id != seg_id]
        save_project(self.project, "project.json")
        self.populate_segments_table()
        QMessageBox.information(self, "Success", f"Segment ID {seg_id} deleted.")

    def save_settings(self):
        self.project.settings["llm"] = self.combo_llm.currentText()
        self.project.settings["voice"] = self.input_voice.text()
        save_project(self.project, "project.json")
        QMessageBox.information(self, "Success", "Settings saved successfully!")

    def show_error(self, err):
        QMessageBox.critical(self, "Error", f"An error occurred:\n{str(err)}")

def global_exception_handler(exctype, value, tb):
    err_msg = "".join(traceback.format_exception(exctype, value, tb))
    print(err_msg, file=sys.stderr)
    QMessageBox.critical(None, "Unhandled Exception", err_msg)

if __name__ == "__main__":
    sys.excepthook = global_exception_handler
    app = QApplication(sys.argv)
    app.setStyleSheet(DARK_QSS)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
