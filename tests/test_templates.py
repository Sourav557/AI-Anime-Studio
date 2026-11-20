"""Template presets must match dialog option data."""
from PySide6.QtWidgets import QApplication

from core.templates import TEMPLATES
from ui.dialogs.new_project import NewProjectDialog, RESOLUTIONS


def test_templates_are_complete_and_match_resolution_data():
    allowed_types = {"video", "comic", "shorts"}
    resolutions = {data for data, _label in RESOLUTIONS}
    for key, data in TEMPLATES.items():
        assert key
        assert data["type"] in allowed_types
        assert data["resolution"] in resolutions
        assert data["fps"] in (24, 25, 30, 60)
        assert data["name"]


def test_template_prefills_dialog():
    app = QApplication.instance() or QApplication([])
    dialog = NewProjectDialog(template="anime_60")
    assert dialog.name_edit.text() == "60s Anime Recap"
    assert dialog.type_combo.currentData() == "video"
    assert dialog.resolution_combo.currentData() == (1080, 1920, "9:16")
    assert dialog.fps_combo.currentData() == 30
    dialog.close()
    app.processEvents()
