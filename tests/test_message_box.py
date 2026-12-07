"""Regression test: themed confirmation dialogs must paint readable text."""
import sys

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from ui.theme.components import build_component_qss


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_remove_confirmation_paints_its_message(qapp, theme):
    qapp.setStyleSheet(build_component_qss(theme))
    box = QMessageBox(
        QMessageBox.Question,
        "Remove asset",
        "Remove 'page_1.jpg' from the project?\n\nThe file will not be deleted from disk.",
        QMessageBox.Yes | QMessageBox.No,
    )
    box.setDefaultButton(QMessageBox.No)
    box.show()
    qapp.processEvents()

    label = box.findChild(QLabel, "qt_msgbox_label")
    assert label is not None
    assert "will not be deleted" in label.text()
    image = label.grab().toImage()
    colors = {
        image.pixelColor(x, y).name()
        for y in range(image.height())
        for x in range(image.width())
    }
    # Background-only labels render one color; painted text adds at least one.
    assert len(colors) >= 2
    box.close()
    qapp.setStyleSheet("")
