"""Benchmark timeline open with 1000 clips (Windows, offscreen Qt)."""
from __future__ import annotations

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
from core.project import Project, Segment, Visual, save_project
from ui.components.timeline_editor import TimelineEditorView


def build_project(path, count=1000):
    image = os.path.abspath("acceptance/pilot_5.png")
    project = Project(name="bench1000", source_type="comic", source_files=[])
    project.settings.update({"width": 1080, "height": 1920, "fps": 30})
    project.segments = [
        Segment(id=index + 1, visual=Visual(
            type="image", file=image, start=0, end=1),
            narration=f"Line {index + 1}")
        for index in range(count)
    ]
    save_project(project, path)
    return project


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    folder = tempfile.mkdtemp(prefix="aas_bench_")
    path = os.path.join(folder, "project.json")
    app = QApplication([])
    project = build_project(path, count)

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
        "timeline_from_project_s": round(t1 - t0, 3),
        "view_construct_s": round(t2 - t1, 3),
        "first_frame_s": round(t3 - t2, 3),
        "open_total_s": round(t3 - t0, 3),
        "target_open_s": 2.0,
    }
    print(json.dumps(result))
    view.close()
    app.quit()


if __name__ == "__main__":
    main()
