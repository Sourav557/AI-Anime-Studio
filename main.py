"""UI Sub-step 1 & 2: Main window shell, segments management screen, editing, and deletion."""
import sys
import os
import traceback
from PySide6.QtCore import Qt, Signal, QThread
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QListWidget, QStackedWidget, QLabel, QPushButton, QFileDialog,
    QMessageBox, QProgressBar, QTableWidget, QTableWidgetItem, QLineEdit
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
QListWidget, QTableWidget {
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
QLineEdit {
    background-color: #3c3c3c;
    color: white;
    border: 1px solid #555555;
    padding: 4px;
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
        if os.path.exists("project.json"):
            try:
                self.project = load_project("project.json")
            except Exception:
                pass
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
        self.proj_label = QLabel(f"Loaded project: {self.project.name} ({len(self.project.segments)} segments)")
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

        # Placeholder pages for 2-5
        for name in ["Shorts", "Thumbnails", "Export", "Settings"]:
            p = QWidget()
            l = QVBoxLayout(p)
            l.addWidget(QLabel(f"{name} Screen (Placeholder)"))
            self.stack.addWidget(p)

        main_layout.addWidget(self.stack)
        self.setCentralWidget(central_widget)

    def switch_page(self, index):
        if index == 1:
            self.populate_segments_table()
        self.stack.setCurrentIndex(index)

    def new_project(self):
        self.project = Project(name="new_project")
        save_project(self.project, "project.json")
        self.proj_label.setText("New project created and saved to project.json")
        QMessageBox.information(self, "Success", "New project created!")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Project", "", "JSON Files (*.json)")
        if path:
            try:
                self.project = load_project(path)
                self.proj_label.setText(f"Loaded project: {self.project.name} ({len(self.project.segments)} segments)")
                QMessageBox.information(self, "Success", f"Loaded project: {self.project.name}")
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

    def populate_segments_table(self):
        self.table_segments.setRowCount(len(self.project.segments))
        for row, seg in enumerate(self.project.segments):
            self.table_segments.setItem(row, 0, QTableWidgetItem(str(seg.id)))
            self.table_segments.setItem(row, 1, QTableWidgetItem(str(seg.visual.start)))
            self.table_segments.setItem(row, 2, QTableWidgetItem(str(seg.visual.end)))

            narration_item = QTableWidgetItem(seg.narration)
            self.table_segments.setItem(row, 3, narration_item)

            edited_item = QTableWidgetItem("Yes" if seg.user_edited else "No")
            self.table_segments.setItem(row, 4, edited_item)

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
