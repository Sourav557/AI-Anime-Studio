"""Multi-frame vision analysis: structured, confidence-scored story beats."""
import logging
import os
from typing import Callable, List, Optional

from core.ai.base import LLMProvider
from core.ffmpeg_utils import run_ffmpeg
from core.perception.ocr import get_ocr_backend
from core.perception.schema import SceneAnalysis
from core.project import Project

logger = logging.getLogger(__name__)

DEFAULT_FRAME_COUNT = 3


def _frame_for_segment(segment, position: float = 0.5, index: int = 0) -> str:
    source = segment.visual.file
    if not source or not os.path.exists(source):
        raise FileNotFoundError(f"Segment {segment.id} visual source not found: {source}")
    if segment.visual.type == "image":
        return source
    from core.paths import data_dir
    import hashlib
    out_dir = os.path.join(data_dir(), "analysis_frames")
    os.makedirs(out_dir, exist_ok=True)
    # Include source identity: segment ids repeat across projects and the
    # old names let projects overwrite each other's analysis frames.
    source_key = hashlib.sha1(
        os.path.abspath(source).encode()).hexdigest()[:8]
    out_path = os.path.join(
        out_dir, f"analysis_{source_key}_seg_{segment.id}_{index}.jpg")
    duration = max(0.0, segment.visual.end - segment.visual.start)
    timestamp = segment.visual.start + duration * max(0.0, min(1.0, position))
    run_ffmpeg([
        "-ss", str(timestamp),
        "-i", source,
        "-frames:v", "1",
        "-q:v", "2",
        "-y", out_path,
    ])
    return out_path


def _frames_for_segment(segment, frame_count: int = DEFAULT_FRAME_COUNT) -> List[str]:
    if segment.visual.type == "image":
        return [_frame_for_segment(segment)]
    count = max(1, min(5, int(frame_count)))
    if count == 1:
        return [_frame_for_segment(segment, 0.5, 0)]
    positions = [(i + 1) / (count + 1) for i in range(count)]
    return [_frame_for_segment(segment, position, index)
            for index, position in enumerate(positions)]


def analyze_segments(
    project: Project,
    provider: LLMProvider,
    on_progress: Optional[Callable[[float], None]] = None,
    force: bool = False,
) -> Project:
    """Analyze each segment with frames sampled across the scene.

    The provider must return strict scene-analysis JSON. Malformed output raises
    instead of silently degrading into untracked prose.
    """
    if not project.segments:
        raise ValueError("No segments to analyze. Ingest the source first.")
    from core.ai.script import prompt_path
    template_path = prompt_path("analysis.txt")
    if not os.path.exists(template_path):
        raise FileNotFoundError(f"Prompt template not found: {template_path}")
    with open(template_path, "r", encoding="utf-8") as f:
        template = f.read()

    frame_count = int(project.settings.get("analysis_frames", DEFAULT_FRAME_COUNT))
    ocr_backend = get_ocr_backend(project.settings)
    total = len(project.segments)
    for index, segment in enumerate(project.segments, start=1):
        if segment.analysis and segment.analysis_data and not force:
            if on_progress:
                on_progress(index / total * 100.0)
            continue
        frames = _frames_for_segment(segment, frame_count)
        if ocr_backend is not None:
            try:
                segment.ocr_text = ocr_backend.read(frames[len(frames) // 2])
            except Exception as exc:
                raise RuntimeError(
                    f"OCR failed for segment {segment.id}: {exc}") from exc
        dialogue = "\n".join(
            f"[{d.start:.1f}-{d.end:.1f}] {d.text}" for d in segment.dialogue) or "None"
        prompt = template.format(
            cast=project.cast or "Not specified",
            story_so_far=project.story_so_far or "Beginning of the story.",
            dialogue=dialogue,
            ocr_text=segment.ocr_text or "None",
            duration=max(0.0, segment.visual.end - segment.visual.start),
        )
        try:
            raw = provider.generate_with_images(
                prompt, frames,
                system_prompt="You are an expert anime recap story analyst.")
            observation = SceneAnalysis.from_json_text(raw)
        except Exception as exc:
            raise RuntimeError(
                f"Failed to analyze segment {segment.id}: {exc}") from exc
        segment.analysis = observation.summary
        segment.analysis_data = observation.to_dict()
        segment.analysis_confidence = observation.confidence
        segment.characters = observation.characters
        if on_progress:
            on_progress(index / total * 100.0)
    return project
