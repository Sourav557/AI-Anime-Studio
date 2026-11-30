"""One clock and one audio path for preview playback.

The editor must not maintain a Qt clock, a video clock and an audio clock that
drift independently. This module owns the shared time source and the native audio
output; UI code only reads ``position`` and calls ``stop``.
"""
from __future__ import annotations

import os
import time
from typing import Optional


class PlaybackClock:
    """Monotonic playback position with pause and seek support."""

    def __init__(self) -> None:
        self._anchor = 0.0
        self._started: Optional[float] = None
        self.rate = 1.0

    @property
    def is_running(self) -> bool:
        return self._started is not None

    def start(self, position: float = 0.0, rate: float = 1.0) -> None:
        self._anchor = max(0.0, float(position))
        self.rate = max(0.1, min(8.0, float(rate)))
        self._started = time.perf_counter()

    def stop(self) -> None:
        if self._started is not None:
            self._anchor = self.position
        self._started = None

    def seek(self, position: float) -> None:
        self._anchor = max(0.0, float(position))
        if self._started is not None:
            self._started = time.perf_counter()

    def restart(self) -> None:
        self._started = time.perf_counter()
        self._anchor = 0.0

    def elapsed(self) -> float:
        """Milliseconds since the clock started (Qt-compatible helper)."""
        if self._started is None:
            return 0.0
        return (time.perf_counter() - self._started) * 1000.0

    def isValid(self) -> bool:
        return self._started is not None

    def invalidate(self) -> None:
        self.stop()

    @property
    def position(self) -> float:
        if self._started is None:
            return self._anchor
        return self._anchor + (time.perf_counter() - self._started) * self.rate


class AudioOutput:
    """Native Windows audio output with a no-op fallback for tests."""

    def __init__(self) -> None:
        self._playing = False
        self._path: Optional[str] = None

    @property
    def is_playing(self) -> bool:
        return self._playing

    def play(self, path: str) -> bool:
        if not path or not os.path.isfile(path):
            return False
        self._path = path
        if os.name == "nt":
            try:
                import winsound
                winsound.PlaySound(
                    path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                self._playing = True
                return True
            except Exception:
                self._playing = False
                return False
        self._playing = False
        return False

    def stop(self) -> None:
        if os.name == "nt":
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        self._playing = False
        self._path = None


class PlaybackEngine:
    """Shared clock plus native audio for one preview playback session."""

    def __init__(self) -> None:
        self.clock = PlaybackClock()
        self.audio = AudioOutput()
        self.duration = 0.0

    def play(self, duration: float, position: float = 0.0,
             audio_path: Optional[str] = None, rate: float = 1.0) -> None:
        self.duration = max(0.0, float(duration))
        self.clock.start(position, rate)
        if audio_path:
            self.audio.play(audio_path)

    def stop(self) -> None:
        self.audio.stop()
        self.clock.stop()

    @property
    def position(self) -> float:
        return min(self.duration, self.clock.position)

    @property
    def is_playing(self) -> bool:
        return self.clock.is_running and self.position < self.duration
