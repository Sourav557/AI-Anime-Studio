"""Tests for structured crash report generation."""
from core.crash_reporting import write_crash_report


def test_crash_report_contains_traceback(tmp_path):
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        import sys
        path = write_crash_report(*sys.exc_info(), root=str(tmp_path))
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    assert "RuntimeError: boom" in text
    assert "traceback:" in text
    assert "Anime AI Studio crash report" in text
