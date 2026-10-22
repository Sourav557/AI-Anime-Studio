"""Tests for core/audio/mixer.py timing fit logic."""
import asyncio
import pytest
from core.project import Project, Segment, Visual
from core.audio.mixer import process_segment_audio_and_timing

def test_timing_fit_logic(tmp_path):
    proj = Project(name="test_audio_fit")
    seg = Segment(id=1, visual=Visual(start=0.0, end=1.0), narration="Short test audio sentence.")
    proj.add_segment(seg)

    audio_dir = str(tmp_path / "audio")

    async def run_test():
        results = await process_segment_audio_and_timing(proj, llm_provider=None, output_audio_dir=audio_dir)
        return results

    results = asyncio.run(run_test())
    assert len(results) == 1
    assert results[0]["id"] == 1
    assert proj.segments[0].audio.file is not None
    assert proj.segments[0].audio.duration is not None
