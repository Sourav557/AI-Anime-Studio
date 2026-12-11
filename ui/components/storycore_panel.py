"""StoryCore desktop panel: pick episode, build recap, show result."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout,
)

from core.storycore.pipeline import build_recap


class StoryCoreWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, video: str, seconds: float, bed: bool, voice: bool):
        super().__init__()
        self.video = video
        self.seconds = seconds
        self.bed = bed
        self.voice = voice

    def run(self):
        try:
            result = build_recap(
                self.video, target_seconds=self.seconds,
                out_dir="E:/Anime AI Studio Data/storycore_ui",
                voice=self.voice, use_bed=self.bed)
            self.finished_ok.emit({
                "shots": len(result.memory.shots),
                "scenes": len(result.memory.scenes),
                "lines": len(result.plan.lines),
                "duration": round(result.timeline.duration, 2),
                "report": result.report_path,
            })
        except Exception as exc:
            self.failed.emit(str(exc))


class StoryCoreDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("StoryCore — Anime Recap")
        self.resize(620, 430)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Source episode"))
        row = QHBoxLayout()
        self.video = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.video, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        layout.addWidget(QLabel("Target duration (seconds)"))
        self.seconds = QDoubleSpinBox()
        self.seconds.setRange(15, 600)
        self.seconds.setValue(60)
        layout.addWidget(self.seconds)
        self.bed = QCheckBox("Music / SFX bed under narration")
        self.bed.setChecked(True)
        self.voice = QCheckBox("Generate TTS narration")
        self.voice.setChecked(True)
        layout.addWidget(self.bed)
        layout.addWidget(self.voice)
        self.build_btn = QPushButton("Build Recap")
        self.build_btn.setObjectName("primaryBtn")
        self.build_btn.clicked.connect(self._build)
        layout.addWidget(self.build_btn)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)
        self.worker = None

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select episode", "", "Video (*.mp4 *.mkv *.webm *.mov)")
        if path:
            self.video.setText(path)

    def _build(self):
        video = self.video.text().strip()
        if not Path(video).is_file():
            QMessageBox.warning(self, "StoryCore", "Select a real video file.")
            return
        self.build_btn.setEnabled(False)
        self.log.setPlainText("Building recap…\n")
        self.worker = StoryCoreWorker(
            video, self.seconds.value(), self.bed.isChecked(),
            self.voice.isChecked())
        self.worker.finished_ok.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _done(self, data: dict):
        self.build_btn.setEnabled(True)
        self.log.appendPlainText(
            f"Done: {data['lines']} lines, {data['duration']}s\n"
            f"Report: {data['report']}")
        QMessageBox.information(self, "StoryCore", "Recap built:\n" + data["report"])

    def _failed(self, message: str):
        self.build_btn.setEnabled(True)
        self.log.appendPlainText("Failed: " + message)
        QMessageBox.critical(self, "StoryCore", message)
