"""Multicam alignment tests."""
import numpy as np

from core.editor.model import TimelineClip
from core.editor.multicam import find_offset
from core.editor.render import _active_angle


def test_cross_correlation_finds_delay():
    sample_rate = 8000
    reference = np.random.default_rng(2).normal(
        0, 1000, sample_rate * 2).astype(np.float32)
    delayed = np.concatenate([
        np.zeros(sample_rate // 2, dtype=np.float32),
        reference[:-sample_rate // 2],
    ])
    offset = find_offset(reference, delayed, sample_rate, max_seconds=2.0)
    assert abs(offset - 0.5) < 0.02


def test_angle_offset_is_selected(tmp_path):
    first = tmp_path / "one.mp4"
    second = tmp_path / "two.mp4"
    first.write_bytes(b"1")
    second.write_bytes(b"2")
    clip = TimelineClip(
        source_path=str(first), start=0.0, duration=2.0,
        angles=[str(first), str(second)], angle_index=1,
        angle_offsets=[0.0, 0.75])
    path, offset = _active_angle(clip)
    assert path == str(second)
    assert offset == 0.75
