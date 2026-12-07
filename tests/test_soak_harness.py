import pytest

from tools.soak_real_videos import build_timeline, discover, run


def test_discover_and_timeline(tmp_path):
    for index in range(2):
        (tmp_path / f"clip{index}.mp4").write_bytes(b"x")
    paths = discover(str(tmp_path))
    assert len(paths) == 2
    timeline = build_timeline(paths)
    assert len(timeline.clips) == 2
    assert timeline.duration == 4.0


def test_requires_real_minimum(tmp_path):
    (tmp_path / "one.mp4").write_bytes(b"x")
    with pytest.raises(SystemExit):
        run(str(tmp_path), minimum=2)
