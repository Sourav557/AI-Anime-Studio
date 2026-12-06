"""Measure cold installed-exe startup to first show marker."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time


def main():
    exe = os.environ.get(
        "ANIME_BENCH_EXE",
        r"E:\Anime AI Studio Builds\AssembleCore68\AnimeAIStudioFull.exe")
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
    start = time.perf_counter()
    process = subprocess.Popen([exe], env=env)
    shown = None
    deadline = start + 30
    while time.perf_counter() < deadline:
        if os.path.exists(marker):
            with open(marker, encoding="utf-8") as handle:
                lines = handle.readlines()
            if lines:
                shown = float(lines[-1].split()[0])
                break
        time.sleep(0.02)
    elapsed = (shown - time.time()) if shown else None
    # marker timestamp uses the same wall clock; recompute against process start
    if shown is not None:
        elapsed = shown - (time.time() - (time.perf_counter() - start))
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
    print(json.dumps({
        "exe": exe,
        "startup_to_show_s": None if elapsed is None else round(elapsed, 3),
        "target_s": 2.0,
        "pass": elapsed is not None and elapsed <= 2.0,
    }))


if __name__ == "__main__":
    main()

