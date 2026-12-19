"""Golden path: synthetic episode -> recap -> editor project -> export."""
import os
import shutil

import pytest


def test_golden_path_end_to_end(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    from tools.golden_path import run_golden_path
    report = run_golden_path(str(tmp_path / "golden"))
    assert report["timeline_clips"] >= 1
    assert report["timeline_duration"] > 0
    assert os.path.exists(report["project"])
    assert os.path.exists(report["output"])
    assert report["output_bytes"] > 1000
    # Export duration tracks the timeline (no silent truncation).
    assert abs(report["output_duration"]
               - report["timeline_duration"]) < 1.0
