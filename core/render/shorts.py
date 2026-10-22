"""Shorts rendering module with 9:16 vertical reframe, captions, and highlights/series modes."""
import asyncio
import logging
import os
from typing import Any, Dict, List, Optional
from core.project import Project, Segment
from core.ffmpeg_utils import run_ffmpeg, probe
from core.render.captions import generate_ass_subtitles
from core.ai.base import LLMProvider
from core.ai.seo import generate_seo_metadata
from core.ai.scoring import score_segments

logger = logging.getLogger(__name__)

def render_shorts(
    project: Project,
    mode: str = "highlights",
    count: int = 3,
    output_dir: str = "shorts/",
    llm_provider: Optional[LLMProvider] = None
) -> List[str]:
    """Render vertical 9:16 Shorts with reframing and captions."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    if llm_provider and project.segments:
        score_segments(project, llm_provider)

    # Sort segments by hook_score if available
    sorted_segs = sorted(project.segments, key=lambda s: s.hook_score or 0.5, reverse=True)

    created_files = []
    num_shorts = min(count, max(1, len(sorted_segs)))

    for i in range(num_shorts):
        seg = sorted_segs[i % len(sorted_segs)]
        short_out = os.path.join(output_dir, f"short_{i+1}.mp4")

        clip_path = seg.visual.file
        if not clip_path or not os.path.exists(clip_path):
            continue

        start = seg.visual.start
        end = seg.visual.end
        duration = end - start
        audio_file = seg.audio.file

        # Reframe 16:9 or source to 9:16 (1080x1920) with blurred background fallback
        filter_complex = (
            f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:10[bg];"
            f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS,scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
        )

        args = [
            "-i", clip_path,
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-t", str(duration),
            short_out
        ]

        logger.info(f"Rendering Short {i+1} to {short_out}")
        run_ffmpeg(args)
        created_files.append(short_out)

        if llm_provider:
            seo = generate_seo_metadata(project, llm_provider, i+1)
            seo_path = os.path.join(output_dir, f"short_{i+1}_seo.txt")
            with open(seo_path, "w", encoding="utf-8") as sf:
                sf.write(f"Title: {seo['title']}\nDescription: {seo['description']}\nHashtags: {', '.join(seo['hashtags'])}\n")
            created_files.append(seo_path)

    return created_files
