"""StoryCore desktop panel: pick episode, build recap, show result."""
from __future__ import annotations
import os
from core.paths import data_dir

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

    def __init__(self, video: str, seconds: float, bed: bool, voice: bool,
                 full: bool = False):
        super().__init__()
        self.video = video
        self.seconds = seconds
        self.bed = bed
        self.voice = voice
        self.full = full

    def run(self):
        try:
            if self.full:
                from core.ai.script import get_provider
                import os
                provider = get_provider(
                    os.environ.get("ANIME_LLM_PROVIDER", "ollama"))
                from core.storycore.continuous import run_continuous
                data = run_continuous(self.video, provider,
                                      os.path.join(data_dir(), "storycore_ui"))
                self.finished_ok.emit({
                    "shots": 0, "scenes": 0, "lines": data["lines"],
                    "duration": data["duration"], "report": "",
                    "video": data["video"]})
                return
            result = build_recap(
                self.video, target_seconds=self.seconds,
                out_dir=os.path.join(data_dir(), "storycore_ui"),
                voice=self.voice, use_bed=self.bed)
            from core.storycore.render import render_recap
            out = Path(os.path.join(data_dir(), "storycore_ui")) / (Path(self.video).stem + ".mp4")
            rendered = render_recap(result, str(out))
            self.finished_ok.emit({
                "shots": len(result.memory.shots),
                "scenes": len(result.memory.scenes),
                "lines": len(result.plan.lines),
                "duration": round(result.timeline.duration, 2),
                "report": result.report_path,
                "video": rendered["path"],
            })
        except Exception as exc:
            import traceback
            log = Path(os.path.join(data_dir(), "storycore_ui/worker_error.log"))
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(traceback.format_exc(), encoding="utf-8")
            self.failed.emit(f"{exc}\n\nLog: {log}")


class StoryCoreDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("StoryCore — Anime Recap")
        self.resize(720, 560)
        self.setStyleSheet(
            "QDialog { background:#15151e; color:#f0f0f5; }"
            "QLabel, QCheckBox { color:#f0f0f5; font-size:13px; }"
            "QLineEdit, QDoubleSpinBox { background:#222230; color:#fff;"
            " border:1px solid #44445a; padding:8px; min-height:26px; }"
            "QPushButton { background:#6d5dfc; color:white; padding:9px;"
            " border-radius:6px; }")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("SOURCE EPISODE"))
        row = QHBoxLayout()
        self.video = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row.addWidget(self.video, 1)
        row.addWidget(browse)
        layout.addLayout(row)
        layout.addWidget(QLabel("TARGET DURATION (SECONDS)"))
        self.seconds = QDoubleSpinBox()
        self.seconds.setRange(15, 600)
        self.seconds.setValue(60)
        self.seconds.setMinimumHeight(34)
        layout.addWidget(self.seconds)
        self.bed = QCheckBox("Music / SFX bed under narration")
        self.bed.setChecked(True)
        self.full = QCheckBox("Full-length continuous narration")
        self.full.setChecked(True)
        layout.addWidget(self.full)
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
        from pathlib import Path as _Path
        import datetime
        log = _Path(os.path.join(data_dir(), "storycore_ui/build_click.log"))
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(
                f"{datetime.datetime.now().isoformat()} path={video!r} "
                f"exists={_Path(video).is_file()} full={self.full.isChecked()}\n")
            handle.flush()
        if not Path(video).is_file():
            QMessageBox.warning(self, "StoryCore", "Select a real video file.")
            return
        self.build_btn.setEnabled(False)
        self.log.setPlainText("Building recap…\n")
        self.worker = StoryCoreWorker(
            video, self.seconds.value(), self.bed.isChecked(),
            self.voice.isChecked(), full=self.full.isChecked())
        self.worker.finished_ok.connect(self._done)
        self.worker.failed.connect(self._failed)
        self.worker.start()

    def _done(self, data: dict):
        self.build_btn.setEnabled(True)
        self.log.appendPlainText(
            f"Done: {data['lines']} lines, {data['duration']}s\n"
            f"Video: {data.get('video','')}\nReport: {data['report']}")
        QMessageBox.information(self, "StoryCore", "Recap built:\n" + data["report"])

    def _failed(self, message: str):
        self.build_btn.setEnabled(True)
        self.log.appendPlainText("Failed: " + message)
        QMessageBox.critical(self, "StoryCore", message)
