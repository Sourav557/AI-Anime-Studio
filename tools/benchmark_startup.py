"""Measure installed-exe startup phases to first show marker."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time


def main():
    exe = os.environ.get(
        "ANIME_BENCH_EXE",
        r"E:\Anime AI Studio Builds\AssembleCore73\AnimeAIStudioFull.exe")
    if not os.path.exists(exe):
        raise FileNotFoundError(exe)
    folder = tempfile.mkdtemp(prefix="aas_startup_")
    marker = os.path.join(folder, "startup.log")
    env = dict(os.environ)
    env.update({
        "ANIME_SKIP_LOCK": "1",
        "ANIME_DATA_DIR": r"E:\Anime AI Studio Data",
        "ANIME_STARTUP_LOG": marker,
    })
    launch_wall = time.time()
    process = subprocess.Popen([exe], env=env)
    marks = {}
    deadline = launch_wall + 40
    while time.time() < deadline:
        if os.path.exists(marker):
            try:
                with open(marker, encoding="utf-8") as handle:
                    rows = [line.split() for line in handle if line.strip()]
                marks = {row[1]: float(row[0]) for row in rows}
            except (OSError, IndexError, ValueError):
                marks = {}
            if "show" in marks:
                break
        time.sleep(0.02)
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
    phases = {}
    if "enter" in marks and "show" in marks:
        phases = {
            "imports_s": round(marks["enter"] - launch_wall, 3),
            "qapp_s": round(marks["qapp"] - marks["enter"], 3),
            "window_s": round(marks["window"] - marks["qapp"], 3),
            "show_s": round(marks["show"] - marks["window"], 3),
        }
    elapsed = marks["show"] - launch_wall if "show" in marks else None
    print(json.dumps({
        "exe": exe,
        "startup_to_show_s": None if elapsed is None else round(elapsed, 3),
        "phases": phases,
        "target_s": 2.0,
        "pass": elapsed is not None and elapsed <= 2.0,
    }))


if __name__ == "__main__":
    main()




