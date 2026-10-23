"""Vision analysis pass: turn scenes and panels into story beats before scripting."""
import logging
import os
from typing import Callable, Optional

from core.ai.base import LLMProvider
from core.ffmpeg_utils import run_ffmpeg
from core.project import Project

logger = logging.getLogger(__name__)


def _frame_for_segment(segment) -> str:
    source = segment.visual.file
    if not source or not os.path.exists(source):
        raise FileNotFoundError(f"Segment {segment.id} visual source not found: {source}")
    if segment.visual.type == "image":
        return source
    out_dir = "samples/frames"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"analysis_seg_{segment.id}.jpg")
    midpoint = (segment.visual.start + segment.visual.end) / 2
    run_ffmpeg([
        "-ss", str(max(0.0, midpoint)),
        "-i", source,
        "-frames:v", "1",
        "-q:v", "2",
        "-y", out_path,
    ])
    return out_path


def analyze_segments(
    project: Project,
    provider: LLMProvider,
    on_progress: Optional[Callable[[float], None]] = None,
    force: bool = False,
) -> Project:
    """Analyze each segment with the chosen multimodal provider and store story beats."""
    if not project.segments:
        raise ValueError("No segments to analyze. Ingest the source first.")
    template_path = os.path.join("prompts", "analysis.txt")
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Prompt template not found: {template_path}")
    with open(template_path, "r", encoding="utf-8") as f:
        template = f.read()

    total = len(project.segments)
    for index, segment in enumerate(project.segments, start=1):
        if segment.analysis and not force:
            if on_progress:
                on_progress(index / total * 100.0)
            continue
        frame = _frame_for_segment(segment)
        dialogue = "\n".join(f"[{d.start:.1f}-{d.end:.1f}] {d.text}" for d in segment.dialogue) or "None"
        prompt = template.format(
            cast=project.cast or "Not specified",
            story_so_far=project.story_so_far or "Beginning of the story.",
            dialogue=dialogue,
            duration=max(0.0, segment.visual.end - segment.visual.start),
        )
        try:
            analysis = provider.generate_with_images(
                prompt, [frame], system_prompt="You are an expert anime recap story analyst.")
        except Exception as exc:
            raise RuntimeError(f"Failed to analyze segment {segment.id}: {exc}") from exc
        segment.analysis = analysis.strip()
        if on_progress:
            on_progress(index / total * 100.0)
    return project
