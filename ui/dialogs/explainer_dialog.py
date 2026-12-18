"""Episode Explainer dialog: pick an episode, run the engine, open result.

Wired to the same core.explainer engine as `cli.py explain-video`, with a
progress bar and cancel. On success it emits the saved Assemble project
path so the main window can open it in the timeline editor.
"""
from __future__ import annotations

import os
import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox,
                               QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QCheckBox, QMessageBox, QProgressBar, QPushButton,
                               QVBoxLayout)


class ExplainerWorker(QThread):
    progress = Signal(str, float, str)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, source: str, out_dir: str, options, parent=None):
        super().__init__(parent)
        self.source = source
        self.out_dir = out_dir
        self.options = options
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            from core.explainer import explain_video
            result = explain_video(
                self.source, self.out_dir, self.options,
                progress=lambda stage, frac, msg:
                    self.progress.emit(stage, frac, msg),
                cancel=self.cancel_event)
            self.finished_ok.emit({
                "outputs": [o["path"] for o in result.outputs],
                "project": result.project_path,
                "report": result.report_path,
                "duration": result.report.get("final_duration", 0.0),
                "beats": len(result.report.get("beats", [])),
                "quality_overall": (
                    (result.report.get("quality", {}).get("final")
                     or {}).get("overall", 0.0)),
                "publishable": result.report.get(
                    "quality", {}).get("publishable", False),
            })
        except Exception as exc:
            self.failed.emit(str(exc))


class ExplainerDialog(QDialog):
    projectReady = Signal(str)

    def __init__(self, parent=None, default_aspect: str = "16:9"):
        super().__init__(parent)
        self.setWindowTitle("Episode Explainer — recap from a whole episode")
        self.resize(640, 520)
        self.worker = None
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            "Drop in a full episode. The engine finds the scenes, "
            "transcribes the dialogue, writes a grounded explainer "
            "script, and renders the original scenes playing under "
            "narration with captions."))
        self.video = QLineEdit()
        self.video.setPlaceholderText("Episode video file…")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.video, 1)
        row.addWidget(browse)
        layout.addLayout(row)

        self.series = QLineEdit()
        self.series.setPlaceholderText("Series title, e.g. Tower of God")
        layout.addWidget(QLabel("Series"))
        layout.addWidget(self.series)
        self.characters = QLineEdit()
        self.characters.setPlaceholderText(
            "Bam: dark-haired boy; Rachel: blonde girl; Rak: giant "
            "crocodile warrior")
        layout.addWidget(QLabel("Character bible (names the narrator may use)"))
        layout.addWidget(self.characters)
        self.synopsis = QLineEdit()
        self.synopsis.setPlaceholderText(
            "Optional: one-sentence synopsis or the question the "
            "recap must answer")
        layout.addWidget(QLabel(
            "Synopsis / central question (needed for publishable "
            "when the video has no dialogue)"))
        layout.addWidget(self.synopsis)

        controls = QHBoxLayout()
        self.target = QDoubleSpinBox()
        self.target.setRange(15, 3600)
        self.target.setValue(60)
        self.target.setSuffix(" s")
        controls.addWidget(QLabel("Target length"))
        controls.addWidget(self.target)
        self.aspect = QComboBox()
        self.aspect.addItems(["16:9", "9:16", "Both"])
        self.aspect.setCurrentText(
            default_aspect if default_aspect in ("16:9", "9:16") else "16:9")
        controls.addWidget(QLabel("Aspect"))
        controls.addWidget(self.aspect)
        self.original = QComboBox()
        self.original.addItems(["Mute original (recommended)",
                                "Duck very low (ambience)",
                                "Keep original"])
        controls.addWidget(QLabel("Original audio"))
        controls.addWidget(self.original)
        layout.addLayout(controls)

        self.out_dir = QLineEdit(os.path.join(
            os.path.expanduser("~"), "AnimeAIStudio", "explainer"))
        self.publishable = QCheckBox(
            "Publishable quality: self-review and repair until the "
            "quality gates pass (slower; result is only labelled "
            "publishable when gates actually pass)")
        layout.addWidget(self.publishable)
        self.consensus = QCheckBox(
            "Consensus-verified vision: describe extra candidate "
            "scenes twice, narrate only agreed facts, discard "
            "ambiguous scenes (recommended; slower). Small vision "
            "models hallucinate -- a 7B model on GPU is best.")
        self.consensus.setChecked(True)
        layout.addWidget(self.consensus)
        self.allow_ungrounded = QCheckBox(
            "Allow ungrounded narration if vision fails "
            "(not recommended: narration may not match the picture)")
        layout.addWidget(self.allow_ungrounded)
        layout.addWidget(QLabel("Output folder"))
        layout.addWidget(self.out_dir)

        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        layout.addWidget(self.bar)
        self.status = QLabel("Ready.")
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        self.btn_run = QPushButton("Build explainer")
        self.btn_run.clicked.connect(self._run)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel)
        buttons.addWidget(self.btn_run, 1)
        buttons.addWidget(self.btn_cancel)
        layout.addLayout(buttons)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose episode video", "",
            "Video (*.mp4 *.mkv *.mov *.webm *.avi);;All files (*)")
        if path:
            self.video.setText(path)

    def _run(self) -> None:
        source = self.video.text().strip()
        if not source or not os.path.isfile(source):
            QMessageBox.warning(self, "Episode Explainer",
                                "Choose an episode video file first.")
            return
        from core.explainer import ExplainerOptions
        aspect = self.aspect.currentText()
        options = ExplainerOptions(
            target_seconds=float(self.target.value()),
            aspects=(["16:9", "9:16"] if aspect == "Both" else [aspect]),
            series=self.series.text().strip(),
            characters=self.characters.text().strip(),
            synopsis=self.synopsis.text().strip(),
            allow_ungrounded=self.allow_ungrounded.isChecked(),
            quality=("publishable" if self.publishable.isChecked()
                     else "standard"),
            max_repair_rounds=2,
            consensus=self.consensus.isChecked(),
            original_audio={"Mute original (recommended)": "mute",
                                "Duck very low (ambience)": "duck",
                                "Keep original": "keep"}[
                    self.original.currentText()])
        self.worker = ExplainerWorker(
            source, self.out_dir.text().strip(), options, parent=self)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.btn_run.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.worker.start()

    def _cancel(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.status.setText("Cancelling…")

    def _on_progress(self, stage: str, frac: float, message: str) -> None:
        self.bar.setValue(int(frac * 1000))
        self.status.setText(f"{stage}: {message}")

    def _finish_ui(self) -> None:
        self.btn_run.setEnabled(True)
        self.btn_cancel.setEnabled(False)

    def _on_done(self, data: dict) -> None:
        self._finish_ui()
        self.bar.setValue(1000)
        self.status.setText(
            f"Done: {data['beats']} beats, {data['duration']:.1f}s, "
            f"quality {data.get('quality_overall', 0):.1f}/10 "
            f"({'publishable' if data.get('publishable') else 'not publishable'}). "
            f"Video: {', '.join(data['outputs'])}")
        answer = QMessageBox.question(
            self, "Episode Explainer",
            "Explainer rendered. Open the project in Assemble to edit "
            "the clips, narration and captions?")
        if answer == QMessageBox.Yes:
            self.projectReady.emit(data["project"])
            self.accept()

    def _on_failed(self, message: str) -> None:
        self._finish_ui()
        self.status.setText(f"Failed: {message}")
        QMessageBox.critical(self, "Episode Explainer", message)
