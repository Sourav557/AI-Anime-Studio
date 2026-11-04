"""Tests for the editable story bible dialog."""
import sys

from PySide6.QtWidgets import QApplication

from core.project import Project
from ui.dialogs.story_bible import StoryBibleDialog


def test_story_bible_dialog_saves_values():
    app = QApplication.instance() or QApplication(sys.argv)
    project = Project(name="bible")
    dialog = StoryBibleDialog(project)
    dialog.premise.setText("A city under siege.")
    dialog.tone.setText("Dark and tense")
    dialog.characters.setPlainText('{"name": "Kael", "role": "hero"}')
    dialog._save()
    bible = project.settings["story_bible"]
    assert bible["premise"] == "A city under siege."
    assert bible["tone"] == "Dark and tense"
    assert bible["characters"][0]["name"] == "Kael"
    dialog.close()
