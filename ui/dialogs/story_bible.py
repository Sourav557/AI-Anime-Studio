"""Editable story bible dialog for professional recap setup."""
from __future__ import annotations

import json

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QTextEdit, QVBoxLayout,
)

from core.ai.story_bible import default_story_bible, save_story_bible
from core.project import Project
from ui.theme.tokens import TOKENS


def _list_text(values):
    result = []
    for value in values or []:
        result.append(json.dumps(value, ensure_ascii=False)
                      if isinstance(value, dict) else str(value))
    return "\n".join(result)


def _parse_list(text):
    values = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("{"):
            try:
                values.append(json.loads(line))
                continue
            except json.JSONDecodeError:
                pass
        values.append(line)
    return values


class StoryBibleDialog(QDialog):
    def __init__(self, project: Project, parent=None, theme="dark"):
        super().__init__(parent)
        self.project = project
        self.theme_name = theme
        self.setWindowTitle("Story Bible")
        self.resize(720, 680)
        self.bible = project.settings.get("story_bible") or default_story_bible(project)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.premise = QLineEdit(str(self.bible.get("premise", "")))
        self.audience = QLineEdit(str(self.bible.get("audience", "")))
        self.tone = QLineEdit(str(self.bible.get("tone", "")))
        self.pov = QLineEdit(str(self.bible.get("pov", "")))
        self.characters = QTextEdit(_list_text(self.bible.get("characters")))
        self.relationships = QTextEdit(_list_text(self.bible.get("relationships")))
        self.terminology = QTextEdit(_list_text(self.bible.get("terminology")))
        self.continuity = QTextEdit(_list_text(self.bible.get("continuity")))
        self.banned = QTextEdit(_list_text(self.bible.get("banned_phrases")))
        for label, widget in (
            ("Premise", self.premise), ("Audience", self.audience),
            ("Tone", self.tone), ("POV / tense", self.pov),
        ):
            form.addRow(label, widget)
        for label, widget in (
            ("Characters (one JSON object per line)", self.characters),
            ("Relationships", self.relationships),
            ("Terminology / pronunciation", self.terminology),
            ("Continuity rules", self.continuity),
            ("Banned phrases", self.banned),
        ):
            widget.setFixedHeight(64)
            form.addRow(label, widget)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._apply_theme()

    def _apply_theme(self):
        t = TOKENS.get(self.theme_name, TOKENS["dark"])
        self.setStyleSheet(f"""
            QDialog {{ background: {t['background']}; color: {t['text']}; }}
            QLabel {{ color: {t['text']}; background: transparent; }}
            QLineEdit, QTextEdit {{
                background: {t['card']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 5px; padding: 5px;
            }}
            QPushButton {{
                background: {t['card']}; color: {t['text']};
                border: 1px solid {t['border']}; border-radius: 5px; padding: 6px 14px;
            }}
            QPushButton:hover {{ border-color: {t['accent']}; }}
        """)

    def _save(self):
        save_story_bible(self.project, {
            "premise": self.premise.text().strip(),
            "audience": self.audience.text().strip(),
            "tone": self.tone.text().strip(),
            "pov": self.pov.text().strip(),
            "characters": _parse_list(self.characters.toPlainText()),
            "relationships": _parse_list(self.relationships.toPlainText()),
            "terminology": _parse_list(self.terminology.toPlainText()),
            "continuity": _parse_list(self.continuity.toPlainText()),
            "banned_phrases": _parse_list(self.banned.toPlainText()),
        })
        self.accept()
