"""Benchmark timeline open: 1000 image clips or real video clips."""
from __future__ import annotations

import ctypes
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ANIME_NO_RECOVERY_PROMPT", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication

from core.editor.model import Timeline
from core.ffmpeg_utils import run_ffmpeg
from core.project import Project, Segment, Visual, save_project
from ui.components.timeline_editor import TimelineEditorView


def memory_mb():
    import psutil
    return round(psutil.Process().memory_info().rss / (1024 * 1024), 1)


def ensure_video(path):
    if os.path.exists(path):
        return path
    run_ffmpeg([
        "-f", "lavfi", "-i", "color=c=gray:s=1280x720:d=5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", path])
    return path


def build_project(path, count, media_type):
    if media_type == "video":
        media = ensure_video(os.path.abspath("acceptance/bench_video.mp4"))
    else:
        media = os.path.abspath("acceptance/pilot_5.png")
    project = Project(name=f"bench{count}", source_type="comic",
                      source_files=[])
    project.settings.update({"width": 1280, "height": 720, "fps": 30})
    project.segments = [
        Segment(id=index + 1, visual=Visual(
            type=media_type, file=media, start=0, end=1))
        for index in range(count)
    ]
    save_project(project, path)
    return project


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    media_type = sys.argv[2] if len(sys.argv) > 2 else "image"
    folder = tempfile.mkdtemp(prefix="aas_bench_")
    path = os.path.join(folder, "project.json")
    app = QApplication([])
    project = build_project(path, count, media_type)

    t0 = time.perf_counter()
    timeline = Timeline.from_project(project)
    t1 = time.perf_counter()
    view = TimelineEditorView(project=project, project_path=path,
                              embedded=True)
    t2 = time.perf_counter()
    view.resize(1280, 800)
    view.show()
    app.processEvents()
    t3 = time.perf_counter()
    result = {
        "clips": len(timeline.clips),
        "media": media_type,
        "timeline_from_project_s": round(t1 - t0, 3),
        "view_construct_s": round(t2 - t1, 3),
        "first_frame_s": round(t3 - t2, 3),
        "open_total_s": round(t3 - t0, 3),
        "working_set_mb": memory_mb(),
        "target_open_s": 2.0,
        "target_memory_mb": 2048,
    }
    print(json.dumps(result))
    view.close()
    app.quit()


if __name__ == "__main__":
    main()
