"""Regression tests for webtoon recap output quality fixes.

Covers: panel pinned to top of vertical canvas, repeated/generic
narration from small local models, broken 3-word caption chunks, and
explicit 16:9 / 9:16 aspect selection.
"""
from typing import List, Optional

from core.ai.base import LLMProvider
from core.ai.script import (
    generate_segment_narration, narration_similarity)
from core.ingest_comic import comic_video_settings
from core.project import Project, Segment, Visual
from core.render.captions import caption_chunks, generate_comic_captions
from core.render.long_video import aspect_size, comic_panel_filter


def test_panel_filter_centers_and_fills_frame():
    for width, height in ((1080, 1920), (1920, 1080)):
        graph = comic_panel_filter(width, height, 4.0, 30)
        # Panel scales to the full canvas, not an 82% box.
        assert f"scale={width * 2}:{height * 2}" in graph
        assert "0.82" not in graph
        # Pad centers the panel; fixed 24:24 offset pinned it to the top.
        assert "pad=" in graph and "(ow-iw)/2:(oh-ih)/2" in graph
        assert ":24:24:" not in graph


def test_aspect_sizes_and_settings(tmp_path):
    assert aspect_size("16:9") == (1920, 1080)
    assert aspect_size("9:16") == (1080, 1920)
    assert aspect_size("auto") is None
    from PIL import Image
    page = tmp_path / "page.jpg"
    Image.new("RGB", (700, 1140)).save(page)
    wide = comic_video_settings(str(page), aspect="16:9")
    assert (wide["width"], wide["height"], wide["aspect_ratio"]) == \
        (1920, 1080, "16:9")
    tall = comic_video_settings(str(page), aspect="9:16")
    assert (tall["width"], tall["height"]) == (1080, 1920)
    auto = comic_video_settings(str(page))
    assert auto["aspect_ratio"] == "9:16"  # tall page, previous behaviour


def test_caption_chunks_are_full_lines():
    text = ("A character grips a sword, eyes set on the sky, "
            "ready for action.")
    lines = caption_chunks(text)
    assert lines == ["A character grips a sword,",
                     "eyes set on the sky, ready for action."]
    assert all(len(line.split()) >= 3 for line in lines)
    # No 3-word fragments like the old chunking produced.
    assert "A character's glowing" not in caption_chunks(
        "A character's glowing smile marks a pivotal moment "
        "of revelation.")


def test_comic_captions_file_has_full_lines(tmp_path):
    ass = tmp_path / "cap.ass"
    generate_comic_captions(
        "A character grips a sword, eyes set on the sky, "
        "ready for action.", 4.0, str(ass), 1080, 1920)
    dialogues = [line for line in ass.read_text().splitlines()
                 if line.startswith("Dialogue:")]
    assert len(dialogues) == 2
    assert "eyes set on the sky, ready for action." in dialogues[1]


class RepeatingProvider(LLMProvider):
    """Small-model behaviour: same generic line for every panel."""

    def generate_text(self, prompt: str,
                      system_prompt: Optional[str] = None) -> str:
        if "story continuity" in (system_prompt or ""):
            return "The story continues."
        return ("A character's glowing smile marks a pivotal "
                "moment of revelation.")

    def generate_with_images(self, prompt: str, image_paths: List[str],
                             system_prompt: Optional[str] = None) -> str:
        return "{}"


def test_repeated_narration_is_replaced_with_grounded_lines():
    proj = Project(name="test_repeat")
    analyses = [
        "A boy with orange hair smiles at a golden creature.",
        "A swordsman raises a red-hilted sword toward the sky.",
        "A crocodile-like beast bares sharp fangs in the dark.",
        "A green-skinned fighter points a blade at the viewer.",
    ]
    for i, analysis in enumerate(analyses, start=1):
        seg = Segment(id=i, visual=Visual(start=0.0, end=5.0),
                      word_budget=15, analysis=analysis)
        proj.add_segment(seg)
    generate_segment_narration(proj, RepeatingProvider())
    lines = [s.narration for s in proj.segments]
    assert len(set(lines)) == len(lines), lines
    for a, b in zip(lines, lines[1:]):
        assert narration_similarity(a, b) < 0.6, (a, b)
    # Fallbacks are grounded in each panel's own analysis.
    assert "sword" in lines[1].lower()
    assert "fangs" in lines[2].lower()
