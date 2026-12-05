"""Qt wrapper around the native D3D11 preview child window."""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget


def _dll_candidates() -> list[Path]:
    root = Path(__file__).resolve().parents[2]
    folders = [root / "engine" / "build"]
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
        folders = [base / "_internal" / "engine", base / "_internal", base]
    return [folder / "anime_preview.dll" for folder in folders]


class NativePreviewSurface(QWidget):
    """Hosts a native D3D11 child window inside a Qt widget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.setAttribute(Qt.WA_DontCreateNativeAncestors, True)
        self._lib = None
        self._handle = None
        self._path = ""
        for path in _dll_candidates():
            if not path.exists():
                continue
            try:
                lib = ctypes.CDLL(str(path))
                lib.anime_preview_create.argtypes = [
                    ctypes.c_void_p, ctypes.c_char_p,
                    ctypes.c_int, ctypes.c_int]
                lib.anime_preview_create.restype = ctypes.c_void_p
                lib.anime_preview_resize.argtypes = [
                    ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
                lib.anime_preview_destroy.argtypes = [ctypes.c_void_p]
                lib.anime_preview_last_error.restype = ctypes.c_char_p
                self._lib = lib
                break
            except OSError:
                continue

    @property
    def available(self) -> bool:
        return self._lib is not None

    def show_image(self, path: str) -> bool:
        if not self.available or not path or not os.path.isfile(path):
            return False
        if self._path == path and self._handle:
            return True
        self._destroy()
        self._path = path
        self._handle = self._lib.anime_preview_create(
            ctypes.c_void_p(int(self.winId())),
            os.path.abspath(path).encode("utf-8"),
            max(16, self.width()), max(16, self.height()))
        return bool(self._handle)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._path and self.isVisible():
            self.show_image(self._path)

    def last_error(self) -> str:
        if self._lib is None:
            return "dll unavailable"
        return self._lib.anime_preview_last_error().decode("utf-8", "replace")

    def _destroy(self) -> None:
        if self._lib is not None and self._handle:
            self._lib.anime_preview_destroy(
                ctypes.c_void_p(self._handle))
        self._handle = None

    def closeEvent(self, event):
        self._destroy()
        super().closeEvent(event)

