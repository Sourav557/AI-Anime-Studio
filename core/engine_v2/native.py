"""ctypes bridge to the native engine DLL."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path


def _candidates() -> list[Path]:
    root = Path(__file__).resolve().parents[2]
    names = ["anime_engine.dll", "libanime_engine.so", "libanime_engine.dylib"]
    folders = [root / "engine" / "build"]
    if getattr(sys, "frozen", False):
        folders.insert(0, Path(sys.executable).parent)
        folders.insert(0, Path(sys.executable).parent / "_internal")
        folders.insert(0, Path(sys.executable).parent / "_internal" / "engine")
    return [folder / name for folder in folders for name in names]


class NativeEngine:
    def __init__(self) -> None:
        self._lib = None
        for path in _candidates():
            if path.exists():
                try:
                    lib = ctypes.CDLL(str(path))
                    lib.anime_engine_play_wav.argtypes = [ctypes.c_char_p]
                    lib.anime_engine_play_wav.restype = ctypes.c_int
                    lib.anime_engine_stop.argtypes = []
                    lib.anime_engine_stop.restype = None
                    lib.anime_engine_is_playing.restype = ctypes.c_int
                    self._lib = lib
                    self.path = path
                    break
                except OSError:
                    continue

    @property
    def available(self) -> bool:
        return self._lib is not None

    def play_wav(self, path: str) -> bool:
        if self._lib is None or not path or not os.path.isfile(path):
            return False
        return bool(self._lib.anime_engine_play_wav(
            os.path.abspath(path).encode("utf-8")))

    def stop(self) -> None:
        if self._lib is not None:
            self._lib.anime_engine_stop()

    def is_playing(self) -> bool:
        return bool(self._lib and self._lib.anime_engine_is_playing())
