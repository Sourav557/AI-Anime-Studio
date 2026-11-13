"""Structured crash reporting without importing UI frameworks."""
from __future__ import annotations

import os
import platform
import time
import traceback


def write_crash_report(exc_type, exc_value, exc_tb, root: str | None = None) -> str:
    """Write a crash report and return its path."""
    base = root or os.getcwd()
    directory = os.path.join(base, "logs")
    os.makedirs(directory, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    path = os.path.join(directory, f"crash_{stamp}.log")
    trace = "".join(
        traceback.format_exception(exc_type, exc_value, exc_tb))
    log_tail = ""
    app_log = os.path.join(directory, "app.log")
    if os.path.exists(app_log):
        try:
            with open(app_log, encoding="utf-8", errors="replace") as handle:
                log_tail = "".join(handle.readlines()[-80:])
        except OSError:
            log_tail = ""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Anime AI Studio crash report\n")
        handle.write(f"time: {stamp}\n")
        handle.write(f"platform: {platform.platform()}\n")
        handle.write(f"python: {platform.python_version()}\n")
        handle.write(f"cwd: {os.getcwd()}\n\n")
        handle.write("traceback:\n")
        handle.write(trace)
        if log_tail:
            handle.write("\nrecent app log:\n")
            handle.write(log_tail)
    return path


def exception_report(exc_type, exc_value, exc_tb, root=None) -> str:
    try:
        return write_crash_report(exc_type, exc_value, exc_tb, root)
    except OSError:
        return ""
