"""Cold thumbnail cache and real video decode benchmarks."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.ffmpeg_utils import run_ffmpeg, tool_path
from core.media_engine.cache import MediaCache


def ensure_video(path):
    if os.path.exists(path):
        return path
    run_ffmpeg([
        "-f", "lavfi", "-i", "color=c=gray:s=1280x720:d=5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", path])
    return path


def main():
    video = ensure_video(os.path.abspath("acceptance/bench_video.mp4"))
    folder = tempfile.mkdtemp(prefix="aas_media_")
    cache = MediaCache(root=folder)
    cold_start = time.perf_counter()
    paths = []
    for index in range(20):
        paths.append(cache.thumbnail(video, seconds=index * 0.2, width=180))
    cold_thumb = time.perf_counter() - cold_start
    warm_start = time.perf_counter()
    for index in range(20):
        cache.thumbnail(video, seconds=index * 0.2, width=180)
    warm_thumb = time.perf_counter() - warm_start

    frame = os.path.join(folder, "frame.jpg")
    decode_start = time.perf_counter()
    subprocess.run([tool_path("ffmpeg"), "-ss", "0", "-i", video,
                    "-frames:v", "1", "-y", frame],
                   capture_output=True, check=True)
    decode = time.perf_counter() - decode_start
    print(json.dumps({
        "cold_thumbnails_20_s": round(cold_thumb, 3),
        "warm_thumbnails_20_s": round(warm_thumb, 3),
        "average_cold_thumb_s": round(cold_thumb / 20, 3),
        "video_decode_frame_s": round(decode, 3),
        "thumbnails": sum(1 for path in paths if path and os.path.exists(path)),
        "frame_exists": os.path.exists(frame),
    }))
    shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
