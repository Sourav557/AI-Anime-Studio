"""ctypes bridge to the native engine DLL."""
from __future__ import annotations

import os
import subprocess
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
        self._player = None
        self._process = None
        ctypes = None
        try:
            import ctypes as _ctypes
            ctypes = _ctypes
        except Exception:
            ctypes = None
        player_names = ["engine_player.exe"]
        for folder in {
            path.parent for path in _candidates()
        }:
            for name in player_names:
                candidate = folder / name
                if candidate.exists():
                    self._player = candidate
                    break
            if self._player:
                break
        for path in (_candidates() if ctypes is not None else []):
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
        return self._lib is not None or self._player is not None

    def play_wav(self, path: str) -> bool:
        if not path or not os.path.isfile(path):
            return False
        if self._lib is not None:
            return bool(self._lib.anime_engine_play_wav(
                os.path.abspath(path).encode("utf-8")))
        if self._player is None:
            return False
        self.stop()
        flags = (subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        self._process = subprocess.Popen(
            [str(self._player), os.path.abspath(path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=flags)
        return True

    def stop(self) -> None:
        if self._lib is not None:
            self._lib.anime_engine_stop()
        if self._process is not None:
            try:
                self._process.terminate()
                self._process.wait(timeout=2)
            except Exception:
                pass
            self._process = None

    def is_playing(self) -> bool:
        if self._lib is not None:
            return bool(self._lib.anime_engine_is_playing())
        return self._process is not None and self._process.poll() is None
