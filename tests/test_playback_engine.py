import time

from core.playback import PlaybackClock, PlaybackEngine


def test_clock_advances_and_pauses():
    clock = PlaybackClock()
    clock.start(2.0)
    time.sleep(0.05)
    assert clock.position >= 2.0
    clock.stop()
    paused = clock.position
    time.sleep(0.03)
    assert clock.position == paused


def test_seek_resets_position():
    clock = PlaybackClock()
    clock.start(0.0)
    clock.seek(5.0)
    assert clock.position >= 5.0


def test_engine_stops_at_duration():
    engine = PlaybackEngine()
    engine.play(0.01, 0.0)
    time.sleep(0.02)
    assert engine.position <= 0.01
    assert engine.is_playing is False
    engine.stop()
