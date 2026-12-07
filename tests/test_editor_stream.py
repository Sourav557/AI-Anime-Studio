"""Continuous decoder smoke test."""
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from ui.components.timeline_editor import PlaybackFrameStream


def test_frame_stream_decodes_frames():
    app = QApplication.instance() or QApplication([])
    frames = []
    worker = PlaybackFrameStream(
        "samples/test.mp4", 0.0, 0.8, 15, 180, 320)
    worker.frameReady.connect(
        lambda image, time_value: frames.append(
            (image.width(), image.height(), time_value)))
    worker.start()
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(15000)
    loop.exec()
    worker.stop()
    worker.wait(2000)
    assert len(frames) >= 5
    assert frames[0][:2] == (180, 320)


def test_reverse_frame_stream_decodes_frames():
    app = QApplication.instance() or QApplication([])
    frames = []
    worker = PlaybackFrameStream(
        "samples/test.mp4", 0.0, 0.6, 15, 180, 320,
        rate=1.0, reverse=True)
    worker.frameReady.connect(lambda image, time_value: frames.append(time_value))
    worker.start()
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(4000)
    loop.exec()
    worker.stop()
    worker.wait(1000)
    assert len(frames) >= 4

