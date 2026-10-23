import os
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from ui.components.home_view import HomeView
from main import MainWindow

def test_render_step_screenshots():
    os.makedirs("docs/screenshots", exist_ok=True)
    app = QApplication.instance()
    if not app:
        app = QApplication([])

    app.setFont(QFont("Inter", 10))

    # Dark Theme Render
    window_dark = MainWindow()
    window_dark.resize(1280, 720)
    window_dark.show()
    app.processEvents()
    window_dark.grab().save("docs/screenshots/step_dark.png")
    window_dark.close()

    # Light Theme Render via toggle button
    window_light = MainWindow()
    window_light.resize(1280, 720)
    window_light.show()
    app.processEvents()
    window_light.home_view.toggle_theme_clicked()
    app.processEvents()
    window_light.grab().save("docs/screenshots/step_light.png")
    window_light.close()

    assert os.path.exists("docs/screenshots/step_dark.png")
    assert os.path.exists("docs/screenshots/step_light.png")
