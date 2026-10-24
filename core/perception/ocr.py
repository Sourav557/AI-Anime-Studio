"""Optional OCR backend interface for comic text and on-screen text."""
import json
import logging
import shlex
import subprocess
from typing import Optional, Protocol

logger = logging.getLogger(__name__)


class OCRBackend(Protocol):
    def read(self, image_path: str) -> str:
        ...


class CommandOCRBackend:
    """Run a local OCR wrapper (manga-ocr, PaddleOCR, etc.) returning JSON."""

    def __init__(self, command: str):
        self.command = command

    def read(self, image_path: str) -> str:
        argv = shlex.split(self.command) + [image_path]
        try:
            result = subprocess.run(argv, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise RuntimeError(f"Could not run OCR backend: {exc}") from exc
        if result.returncode != 0:
            raise RuntimeError(
                f"OCR backend failed ({result.returncode}): {result.stderr.strip()}")
        try:
            return str(json.loads(result.stdout).get("text", "")).strip()
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                'OCR backend must print JSON like {"text": "..."}') from exc


def get_ocr_backend(settings: Optional[dict] = None) -> Optional[OCRBackend]:
    settings = settings or {}
    command = settings.get("ocr_command")
    if not command:
        return None
    return CommandOCRBackend(command)
