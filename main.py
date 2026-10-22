"""UI Sub-step 1: Main window shell, dark theme QSS, error handling, and project/import screen."""
import sys
import os
import traceback
from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QStackedWidget, QLabel, QPushButton, QFileDialog,
    QMessageBox, QProgressBar
)

from core.project import Project, save_project, load_project
from core.ingest_video import ingest_video
from core.ffmpeg_utils import probe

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
QListWidget {
    background-color: #252526;
    border: 1px solid #333333;
    color: #ffffff;
}
QListWidget::item:selected {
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
"""

class WorkerThread(QThread):
    finished = Signal(object)
    error = Signal(Exception)
    progress = Signal(float)

    def __init__(self, func, *args, **kwargs):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            def on_prog(p):
                self.progress.emit(p)
            if "on_progress" in self.func.__code__.co_varnames:
                self.kwargs["on_progress"] = on_prog
            res = self.func(*self.args, **self.kwargs)
            self.finished.emit(res)
        except Exception as e:
            self.error.emit(e)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Anime AI Studio")
        self.resize(1024, 768)
        self.project = Project()
        self.current_worker = None

        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        main_layout = QHBoxLayout(central_widget)

        # Sidebar navigation
        self.sidebar = QListWidget()
        self.sidebar.addItems(["Project & Import", "Segments", "Shorts", "Thumbnails", "Export", "Settings"])
        self.sidebar.setFixedWidth(200)
        self.sidebar.currentRowChanged.connect(self.switch_page)
        main_layout.addWidget(self.sidebar)

        # Stacked pages
        self.stack = QStackedWidget()

        # Page 0: Project & Import
        self.page_project = QWidget()
        proj_layout = QVBoxLayout(self.page_project)
        self.proj_label = QLabel("No project loaded.")
        proj_layout.addWidget(self.proj_label)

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
        proj_layout.addStretch()

        self.stack.addWidget(self.page_project)

        # Placeholder pages for 1-5
        for name in ["Segments", "Shorts", "Thumbnails", "Export", "Settings"]:
            p = QWidget()
            l = QVBoxLayout(p)
            l.addWidget(QLabel(f"{name} Screen (Placeholder)"))
            self.stack.addWidget(p)

        main_layout.addWidget(self.stack)
        self.setCentralWidget(central_widget)

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)

    def new_project(self):
        self.project = Project(name="new_project")
        save_project(self.project, "project.json")
        self.proj_label.setText("New project created and saved to project.json")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", "", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                self.proj_label.setText(f"Loaded project: {self.project.name} ({len(self.project.segments)} segments)")
            except Exception as e:
                self.show_error(e)

    def import_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Video", "", "Video Files (*.mp4 *.mkv *.avi)")
        if path:
            self.project.source_files = [path]
            self.progress_bar.setValue(0)

            def do_ingest():
                return ingest_video(path)

            self.current_worker = WorkerThread(do_ingest)
            self.current_worker.progress.connect(self.progress_bar.setValue)
            self.current_worker.finished.connect.self_on_ingest_finished = lambda res: self.on_ingest_finished(res, path)
            self.current_worker.finished.connect(self.on_ingest_finished)
            self.current_worker.error.connect(self.show_error)
            self.current_worker.start()

    def on_ingest_finished(self, segments_data):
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
