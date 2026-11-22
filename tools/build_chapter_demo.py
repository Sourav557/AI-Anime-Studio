"""Build a full-chapter vertical recap demo from a page folder.

Usage:
  python tools/build_chapter_demo.py --folder E:/pages/chapter --out acceptance/chapter

The LLM provider must have available quota. Vision, story and narration are
generated first; TTS and rendering happen after all text is ready.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.agent.autopilot import auto_edit
from core.ai.script import (
    _clean_narration,
    generate_segment_narration,
    generate_story_outline,
    get_provider,
)
from core.ai.story_bible import generate_story_bible
from core.ai.story_plan import generate_story_plan
from core.ai.vision import analyze_comic_panel
from core.audio.mixer import process_segment_audio_and_timing
from core.editor.model import Timeline, TimelineClip
from core.editor.project_sync import ensure_timeline
from core.editor.render import render_timeline
from core.ingest_comic import ingest_comic_folder
from core.project import Audio, Dialogue, Project, Segment, Visual, save_project


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", required=True)
    parser.add_argument("--out", default="acceptance/full_chapter")
    parser.add_argument("--provider", default="gemini")
    parser.add_argument("--model", default="gemini-3.5-flash")
    parser.add_argument("--voice", default="am_michael")
    parser.add_argument("--tts", default="kokoro")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    project = Project(name="full_chapter_demo", source_type="comic",
                      source_files=[args.folder])
    project.settings.update({
        "width": 1080, "height": 1920, "fps": 30,
        "frame_fill": "blur", "caption_mode": "burn_in",
        "voice": args.voice,
        "voice_profile": {
            "provider": args.tts, "voice": args.voice,
            "rate": "0%", "pitch": "+0Hz",
            "style": "conversational", "master": True,
        },
    })
    rows = ingest_comic_folder(args.folder)
    if args.limit:
        rows = rows[:args.limit]
    for row in rows:
        project.add_segment(Segment(
            id=row["id"], visual=Visual(**row["visual"]),
            dialogue=[Dialogue(**item) for item in row["dialogue"]],
            analysis=row["analysis"], narration=row["narration"],
            word_budget=row["word_budget"], audio=Audio(**row["audio"]),
            characters=row["characters"], hook_score=row["hook_score"],
            user_edited=row["user_edited"]))
    print(f"panels: {len(project.segments)}", flush=True)

    provider = get_provider(args.provider, model=args.model)
    for index, segment in enumerate(project.segments, 1):
        analysis, characters = analyze_comic_panel(segment, project, provider)
        segment.analysis = analysis or segment.analysis
        segment.characters = characters
        print(f"vision {index}/{len(project.segments)}", flush=True)
    generate_story_bible(project, provider)
    generate_story_outline(project, provider)
    generate_story_plan(project, provider)
    generate_segment_narration(project, provider)
    print("script ready", flush=True)
    asyncio.run(process_segment_audio_and_timing(project, provider))
    for segment in project.segments:
        segment.narration = _clean_narration(segment.narration)
        if segment.audio.duration:
            segment.visual.end = segment.visual.start + max(
                0.5, float(segment.audio.duration) + 0.12)
    save_project(project, f"{args.out}.json")

    ensure_timeline(project)
    timeline = auto_edit(Timeline.from_project(project), project)
    ambient = os.path.abspath("samples/audio/pro_ambient.wav")
    if os.path.exists(ambient):
        timeline.add(TimelineClip(
            source_path=ambient, start=0.0,
            duration=min(timeline.duration, 180.0), track=2,
            media_type="audio", role="audio",
            name="Original ambient bed", audio_bus="music",
            volume=0.08, duck=True, duck_level=0.25))
    active = str(project.settings.get("active_sequence", "seq1"))
    project.settings["sequences"][active]["timeline"] = timeline.to_dict()
    save_project(project, f"{args.out}.json")
    render_timeline(timeline, f"{args.out}.mp4", project.settings)
    print(f"done: {args.out}.mp4 ({len(timeline.clips)} clips, "
          f"{timeline.duration:.1f}s)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
