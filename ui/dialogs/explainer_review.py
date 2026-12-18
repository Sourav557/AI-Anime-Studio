"""Beat-sheet review dialog (v9): approve script before render.

One row per shot: thumbnail, role, editable clause, swap-to
verified alternative, drop. This is how professional tools work:
the human editor approves the story before anything renders.
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QHBoxLayout, QLabel,
                               QLineEdit, QScrollArea, QVBoxLayout,
                               QWidget)


class ExplainerReviewDialog(QDialog):
    def __init__(self, review_path: str, parent=None):
        super().__init__(parent)
        self.review_path = review_path
        self.review = json.loads(
            Path(review_path).read_text(encoding="utf-8"))
        tier = self.review.get("tier", {})
        self.setWindowTitle("Review script before rendering")
        self.resize(920, 640)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            f"Quality tier: {tier.get('label', '')}. "
            f"{tier.get('advice', '')}\n"
            "Edit any clause, swap a shot for a verified "
            "alternative, or drop it. Nothing renders until you "
            "approve."))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        rows = QVBoxLayout(body)
        self._edits, self._swaps, self._drops = [], [], []
        alt_ids = ["(keep shot)"] + [
            a["id"] for a in self.review.get("alternatives", [])]
        for shot in self.review["shots"]:
            row = QHBoxLayout()
            thumb = QLabel()
            if shot.get("thumbnail"):
                pix = QPixmap(shot["thumbnail"])
                if not pix.isNull():
                    thumb.setPixmap(pix.scaled(
                        160, 90, Qt.KeepAspectRatio,
                        Qt.SmoothTransformation))
            thumb.setFixedSize(160, 90)
            row.addWidget(thumb)
            col = QVBoxLayout()
            col.addWidget(QLabel(
                f"#{shot['index'] + 1} {shot.get('role', '')} · "
                f"{', '.join(shot.get('clip_labels', []))} · "
                f"confidence {shot.get('confidence')}"))
            edit = QLineEdit(shot["clause"])
            col.addWidget(edit)
            controls = QHBoxLayout()
            swap = QComboBox()
            swap.addItems(alt_ids)
            controls.addWidget(QLabel("Swap:"))
            controls.addWidget(swap, 1)
            drop = QCheckBox("Drop shot")
            controls.addWidget(drop)
            col.addLayout(controls)
            row.addLayout(col, 1)
            rows.addLayout(row)
            self._edits.append(edit)
            self._swaps.append(swap)
            self._drops.append(drop)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(
            "Approve script & render")
        buttons.accepted.connect(self._approve)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _approve(self):
        for shot, edit, swap, drop in zip(
                self.review["shots"], self._edits, self._swaps,
                self._drops):
            shot["clause"] = edit.text().strip()
            shot["drop"] = drop.isChecked()
            choice = swap.currentText()
            shot["swap_to"] = None if choice == "(keep shot)" else choice
        self.review["approved"] = True
        Path(self.review_path).write_text(
            json.dumps(self.review, indent=2), encoding="utf-8")
        self.accept()
