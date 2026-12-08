"""Cross-process locked JSON state files for agent learning.

Windows will not replace a file another process has open, and two writers using
one shared ``.tmp`` path can lose data.  Every state write therefore uses:

* a lock file with bounded retry and stale-lock recovery
* a unique per-process/per-thread temporary file
* read-merge-write under the same lock
"""
from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import contextmanager
from typing import Any, Dict, Iterator


class StateLockError(OSError):
    """Raised when the state file cannot be locked before the deadline."""


@contextmanager
def locked_state(path: str, timeout: float = 8.0) -> Iterator[None]:
    """Exclusive file lock with stale marker recovery."""
    lock_path = os.path.abspath(path) + ".lock"
    parent = os.path.dirname(lock_path)
    os.makedirs(parent, exist_ok=True)
    deadline = time.monotonic() + max(0.1, float(timeout))
    handle = None
    while handle is None:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
            os.write(fd, str(os.getpid()).encode("ascii", "ignore"))
            handle = fd
        except OSError:
            # Windows raises PermissionError, not FileExistsError, when
            # another process has the marker open.  The owner may also
            # remove the marker between the failed open and this check.
            if not os.path.exists(lock_path):
                if time.monotonic() >= deadline:
                    raise StateLockError(
                        f"Timed out waiting for state lock: {lock_path}")
                time.sleep(0.005)
                continue
            try:
                age = time.time() - os.path.getmtime(lock_path)
                if age > 30:
                    os.unlink(lock_path)
                    continue
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise StateLockError(
                    f"Timed out waiting for state lock: {lock_path}")
            time.sleep(0.01)
    try:
        yield
    finally:
        try:
            os.close(handle)
        finally:
            try:
                os.unlink(lock_path)
            except OSError:
                pass


def read_json(path: str) -> Dict[str, Any] | None:
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_json_atomic(path: str, value: Dict[str, Any]) -> None:
    """Write a unique temp file, fsync it, then replace with bounded retry."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    temporary = (f"{path}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        for attempt in range(8):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        try:
            if os.path.exists(temporary):
                os.unlink(temporary)
        except OSError:
            pass
