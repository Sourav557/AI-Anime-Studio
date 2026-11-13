"""Tests for LUT management and FFmpeg diagnostic capture."""
import pytest

from core.ffmpeg_utils import FFmpegError, run_ffmpeg
from core.render.long_video import _effect_filters
from core.project import Segment


def test_lut_filter_is_added(tmp_path):
    lut = tmp_path / "identity.cube"
    lut.write_text("LUT_3D_SIZE 2\n" + "\n".join(
        ["0 0 0", "1 0 0", "0 1 0", "1 1 0",
         "0 0 1", "1 0 1", "0 1 1", "1 1 1"]), encoding="utf-8")
    segment = Segment(id=1, analysis_data={"effects": {
        "lut_path": str(lut)}})
    filters = _effect_filters(segment, 2.0)
    assert "lut3d=file=" in filters
    assert "tetrahedral" in filters


def test_ffmpeg_error_preserves_stderr():
    with pytest.raises(FFmpegError) as error:
        run_ffmpeg(["-i", "definitely_missing_input.mp4", "-f", "null", "-"])
    assert "definitely_missing_input" in error.value.stderr
    assert error.value.stderr.strip()
