"""Read provider secrets from environment or a user-scoped file."""
import os
from pathlib import Path
from typing import Iterable, Optional


def read_secret(env_names: Iterable[str], file_path: Optional[Path] = None) -> Optional[str]:
    """Read a secret without logging it.

    Environment variables take precedence. A key file is intended to live outside
    the repository, e.g. ~/.omniroute/api_key.
    """
    for name in env_names:
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    if file_path is not None:
        try:
            value = file_path.expanduser().read_text(encoding="utf-8").strip()
            return value or None
        except OSError:
            return None
    return None


def omniroute_key_file() -> Path:
    custom = os.environ.get("OMNIROUTE_KEY_FILE")
    if custom:
        return Path(custom)
    return Path.home() / ".omniroute" / "api_key"
