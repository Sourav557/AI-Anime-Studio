"""Transport must not clip at 1366x768 (compact layout)."""
import pytest

pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
from PySide6.QtWidgets import QApplication  # noqa: E402

from core.project import Project  # noqa: E402
from ui.components.timeline_editor import TimelineEditorView  # noqa: E402


def test_transport_fits_1366x768():
    app = QApplication.instance() or QApplication([])
    editor = TimelineEditorView(Project(name="compact"), theme="dark")
    editor.resize(1366, 768)
    editor.show()
    app.processEvents()
    editor._apply_responsive_layout()
    app.processEvents()
    # Playback essentials stay visible and inside the window.
    for widget in (editor.btn_play, editor.lbl_time):
        assert widget.isVisible()
        right = widget.mapTo(editor, widget.rect().topRight()).x()
        assert right <= 1366, f"{widget} clips at {right}"
    # Overflow items hide in compact mode instead of clipping.
    assert not editor.master_meter.isVisible()
    assert not editor.btn_audition.isVisible()
    editor.close()
    app.processEvents()
