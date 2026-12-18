#!/usr/bin/env python3
"""CLI entry point for Anime AI Studio."""
import argparse
import asyncio
import os
import sys
import logging
from core.project import Project, save_project, load_project
from core.ingest_video import ingest_video
from core.ingest_comic import ingest_comic_folder
from core.transcribe import transcribe_video, attach_dialogue_to_segments
from core.ai.script import (
    generate_segment_narration,
    generate_story_outline,
    get_provider,
)
from core.audio.mixer import process_segment_audio_and_timing
from core.director import apply_director_pass
from core.editor.model import Timeline
from core.editor.project_sync import ensure_timeline
from core.editor.render import render_timeline
from core.render.long_video import render_long_video, render_comic_video
from core.render.shorts import render_shorts
from core.thumbnails.compose import compose_thumbnails
from core.cache import get_cache_key, get_cached_result, set_cached_result

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

LLM_CHOICES = [
    "anthropic", "openai", "openrouter", "deepseek", "gemini", "omniroute",
    "ollama", "native", "mock",
]
CAPTION_MODES = ["auto", "safe_area", "burn_in", "off"]


def _canonical_render(project, output):
    """Render the canonical editor timeline, building it if needed."""
    store = project.settings.get("sequences")
    if not isinstance(store, dict) or not store:
        ensure_timeline(project)
        store = project.settings.get("sequences", {})
    active = str(project.settings.get("active_sequence", "")) or "seq1"
    if active not in store and store:
        active = next(iter(store))
    data = store.get(active, {}).get("timeline", {})
    timeline = Timeline.from_dict(data) if data.get("clips") else None
    if timeline is None:
        ensure_timeline(project)
        store = project.settings.get("sequences", {})
        active = project.settings.get("active_sequence", "seq1")
        timeline = Timeline.from_dict(store[active]["timeline"])
    sequence_map = {
        key: value.get("timeline", {}) for key, value in store.items()
        if isinstance(value, dict)}
    render_timeline(timeline, output, dict(project.settings),
                    sequence_map=sequence_map)

def main():
    parser = argparse.ArgumentParser(description="Anime AI Studio CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # project-new command
    parser_new = subparsers.add_parser("project-new", help="Create a new project file")
    parser_new.add_argument("--name", required=True, help="Project name")
    parser_new.add_argument("--source", required=True, help="Source file path (video or comic)")
    parser_new.add_argument("--source-type", default="anime", choices=["anime", "comic"], help="Source type")
    parser_new.add_argument("--output", default="project.json", help="Output project json path")

    # ingest command
    parser_ingest = subparsers.add_parser("ingest", help="Ingest video scenes into project")
    parser_ingest.add_argument("video_path", help="Path to video file")
    parser_ingest.add_argument("--out", default="project.json", help="Output project json path")
    parser_ingest.add_argument("--threshold", type=float, default=27.0, help="Scene detect threshold")
    parser_ingest.add_argument("--min-scene-len", type=float, default=1.5, help="Min scene length in seconds")

    # run-comic command
    parser_comic = subparsers.add_parser("run-comic", help="Ingest comic folder, generate narration, voice, and Ken Burns render")
    parser_comic.add_argument("comic_folder", help="Path to folder containing comic/webtoon chapter images")
    parser_comic.add_argument("--out", default="comic.mp4", help="Output MP4 video path")
    parser_comic.add_argument("--project-out", default="comic_project.json", help="Project JSON output path")
    parser_comic.add_argument("--provider", default="ollama", choices=LLM_CHOICES, help="LLM provider")
    parser_comic.add_argument("--model", default=None, help="LLM model name")
    parser_comic.add_argument("--series", default="",
                              help="Series title, e.g. 'Tower of God'")
    parser_comic.add_argument("--characters", default="",
                              help="Character bible: 'Bam: brown-haired boy; Rachel: blonde girl'")
    parser_comic.add_argument("--aspect", default="auto",
                              choices=["auto", "16:9", "9:16"],
                              help="Output aspect ratio (auto = match first page)")

    # transcribe command
    parser_transcribe = subparsers.add_parser("transcribe", help="Transcribe project video and attach dialogue")
    parser_transcribe.add_argument("project_path", help="Path to project json file")
    parser_transcribe.add_argument("--model", default="small", help="Whisper model size")
    parser_transcribe.add_argument("--device", default="cpu", help="Computation device (cpu/cuda)")
    parser_transcribe.add_argument("--compute-type", default="int8", help="Compute type (int8/float16)")

    # script command
    parser_script = subparsers.add_parser("script", help="Generate narration script using LLM")
    parser_script.add_argument("project_path", help="Path to project json file")
    parser_script.add_argument("--provider", default="ollama", choices=LLM_CHOICES, help="LLM provider")
    parser_script.add_argument("--model", default=None, help="LLM model name")
    parser_script.add_argument("--series", default="",
                               help="Series title, e.g. 'Tower of God'")
    parser_script.add_argument("--characters", default="",
                               help="Character bible: 'Bam: brown-haired boy; Rachel: blonde girl'")

    # voice command
    parser_voice = subparsers.add_parser("voice", help="Generate TTS voice audio and apply timing fit")
    parser_voice.add_argument("project_path", help="Path to project json file")
    parser_voice.add_argument("--provider", default="ollama", choices=LLM_CHOICES, help="LLM provider for shortener retry")
    parser_voice.add_argument("--model", default=None, help="LLM model name")

    # render command
    parser_render = subparsers.add_parser("render", help="Render final long recap video")
    parser_render.add_argument("project_path", help="Path to project json file")
    parser_render.add_argument("--out", default="out.mp4", help="Output MP4 video path")
    parser_render.add_argument("--bgm", default=None, help="Optional background music file path")
    parser_render.add_argument(
        "--captions", default=None, choices=CAPTION_MODES,
        help="Caption policy: safe area, burn-in, or off")
    parser_render.add_argument(
        "--frame-fill", default=None, choices=["blur", "black"],
        help="Background fill for vertical framing")
    parser_render.add_argument(
        "--panel-crop", action="store_true", default=None,
        help="Rebuild with automatic comic panel crop")

    # shorts command
    parser_shorts = subparsers.add_parser("shorts", help="Generate vertical Shorts from project")
    parser_shorts.add_argument("project_path", help="Path to project json file")
    parser_shorts.add_argument("--mode", default="highlights", choices=["highlights", "series"], help="Shorts mode")
    parser_shorts.add_argument("--count", type=int, default=3, help="Number of shorts to generate")
    parser_shorts.add_argument("--out", default="shorts/", help="Output directory for shorts")
    parser_shorts.add_argument("--provider", default="ollama", choices=LLM_CHOICES, help="LLM provider")
    parser_shorts.add_argument("--model", default=None, help="LLM model name")

    # thumbnails command
    parser_thumbs = subparsers.add_parser("thumbnails", help="Generate eye-catching YouTube/TikTok thumbnails")
    parser_thumbs.add_argument("project_path", help="Path to project json file")
    parser_thumbs.add_argument("--out", default="thumbs/", help="Output directory for thumbnails")
    parser_thumbs.add_argument("--provider", default="ollama", choices=LLM_CHOICES, help="LLM provider")
    parser_thumbs.add_argument("--model", default=None, help="LLM model name")

    # run-all command
    parser_runall = subparsers.add_parser("run-all", help="Run full pipeline: ingest, transcribe, script, voice, render")
    parser_runall.add_argument("video_path", help="Path to source video file")
    parser_runall.add_argument("--out", default="out.mp4", help="Output MP4 video path")
    parser_runall.add_argument("--project-out", default="project.json", help="Project JSON output path")
    parser_runall.add_argument("--provider", default="ollama", choices=LLM_CHOICES, help="LLM provider")
    parser_runall.add_argument("--model", default=None, help="LLM model name")
    parser_runall.add_argument(
        "--captions", default="auto", choices=CAPTION_MODES,
        help="Caption policy: safe area, burn-in, or off")
    parser_runall.add_argument(
        "--frame-fill", default="blur", choices=["blur", "black"],
        help="Background fill for vertical framing")
    parser_runall.add_argument(
        "--no-panel-crop", action="store_true",
        help="Disable automatic content crop for comic panels")

    # explain-video command: whole episode -> explained recap video
    parser_explain = subparsers.add_parser(
        "explain-video",
        help="Analyze an episode video and render an explainer/recap "
             "with narration over the original scenes")
    parser_explain.add_argument("input", help="Path to episode video file")
    parser_explain.add_argument("--out-dir", default="explainer_out",
                                help="Output directory")
    parser_explain.add_argument("--series", default="",
                                help="Series title, e.g. 'Tower of God'")
    parser_explain.add_argument(
        "--characters", default="",
        help="Character bible: 'Bam: dark-haired boy; Rachel: blonde girl'")
    parser_explain.add_argument("--target-seconds", type=float, default=60.0,
                                help="Target explainer duration")
    parser_explain.add_argument("--target-minutes", type=float, default=0.0,
                                help="Target duration in minutes "
                                     "(overrides --target-seconds)")
    parser_explain.add_argument("--ratio", type=float, default=0.0,
                                help="Target as a fraction of source "
                                     "duration, e.g. 0.25")
    parser_explain.add_argument("--aspect", default="16:9",
                                choices=["16:9", "9:16", "1:1", "both"],
                                help="Output aspect (both = 16:9 and 9:16)")
    parser_explain.add_argument("--provider", default="ollama",
                                choices=LLM_CHOICES + ["none"],
                                help="LLM/vision provider (none = "
                                     "deterministic evidence script)")
    parser_explain.add_argument("--model", default="qwen2.5vl:3b",
                                help="Model name for the provider")
    parser_explain.add_argument("--no-vision", action="store_true",
                                help="Skip keyframe vision analysis")
    parser_explain.add_argument(
        "--allow-ungrounded", action="store_true",
        help="Allow narration without per-beat vision/dialogue "
             "evidence (not recommended: narration may not match "
             "the picture)")
    parser_explain.add_argument(
        "--vision-montage", action="store_true",
        help="Describe all beats from one contact sheet (much "
             "faster for local CPU vision models)")
    parser_explain.add_argument("--frames-per-beat", type=int, default=3,
                                help="Frames sampled per beat for "
                                     "vision (1 = fastest on CPU)")
    parser_explain.add_argument("--vision-width", type=int, default=224,
                                help="Vision frame width px (smaller = "
                                     "faster on CPU)")
    parser_explain.add_argument("--vision-limit", type=int, default=0,
                                help="Max keyframes to describe (0=auto)")
    parser_explain.add_argument("--no-transcribe", action="store_true",
                                help="Skip dialogue transcription")
    parser_explain.add_argument("--whisper-model", default="small",
                                help="faster-whisper model size")
    parser_explain.add_argument("--language", default=None,
                                help="Dialogue language code (auto if unset)")
    parser_explain.add_argument("--original-audio", default="mute",
                                choices=["mute", "duck", "keep"],
                                help="Original audio: mute (default, "
                                     "narration only), duck (very low "
                                     "ambience), or keep")
    parser_explain.add_argument("--bgm", default="",
                                help="Optional background music file")
    parser_explain.add_argument("--vertical-mode", default="crop",
                                choices=["crop", "blur"],
                                help="9:16 framing: smart crop or blur bg")
    parser_explain.add_argument("--tts-provider", default="",
                                help="TTS provider (default local-first)")
    parser_explain.add_argument("--voice", default="", help="TTS voice")
    parser_explain.add_argument(
        "--quality", default="standard",
        choices=["standard", "publishable"],
        help="publishable = self-review/repair loop until the "
             "quality rubric gates pass (never claimed otherwise)")
    parser_explain.add_argument(
        "--max-repair-rounds", type=int, default=2,
        help="Max repair rounds in publishable quality mode")
    parser_explain.add_argument(
        "--judge-model", default="",
        help="Vision model for publishable self-review judging "
             "(default: same as --model; a small fast model works)")
    parser_explain.add_argument(
        "--no-consensus", action="store_true",
        help="Disable v5 consensus-verified vision (single "
             "description per beat; narration may hallucinate)")
    parser_explain.add_argument(
        "--consensus-model", default="",
        help="Second vision model for consensus (default: "
             "auto-detect a different installed Ollama model)")
    parser_explain.add_argument(
        "--min-confidence", type=float, default=0.45,
        help="Per-beat consensus confidence floor")
    parser_explain.add_argument(
        "--no-clip", action="store_true",
        help="Disable independent CLIP verification (v6; "
             "publishable then cannot be independently verified)")
    parser_explain.add_argument(
        "--mode", default="script-first",
        choices=["script-first", "shot-first"],
        help="script-first (default, professional): story script "
             "from synopsis/dialogue/bible, footage searched per "
             "line. shot-first: old clause pipeline, DRAFT only, "
             "describes visuals not plot, never publishable")
    parser_explain.add_argument(
        "--synopsis", default="",
        help="Story synopsis (REQUIRED for script-first when the "
             "video has no dialogue): plot, names, causality. "
             "Pair with --characters bible")
    parser_explain.add_argument(
        "--no-event-graph", action="store_true",
        help="Disable v8 event-graph shot-level narration")
    parser_explain.add_argument(
        "--plan-only", action="store_true",
        help="Stop after beat sheet; write review.json for human "
             "script approval before rendering")
    parser_explain.add_argument(
        "--approved-plan", default="",
        help="Render from a human-approved review.json")
    parser_explain.add_argument(
        "--candidate-keep", type=int, default=40,
        help="Candidates kept after CLIP prefilter for consensus "
             "vision (lower = faster on CPU, fewer verified shots)")
    parser_explain.add_argument(
        "--no-temporal", action="store_true",
        help="Disable v10 temporal motion/alignment narration")
    parser_explain.add_argument(
        "--no-temporal-vision", action="store_true",
        help="Skip ordered-frames START/CHANGE/END vision pass")
    parser_explain.add_argument("--no-cache", action="store_true",
                                help="Ignore cached analysis/script")

    args = parser.parse_args()

    if args.command == "project-new":
        proj = Project(
            name=args.name,
            source_type=args.source_type,
            source_files=[args.source]
        )
        try:
            save_project(proj, args.output)
            print(f"Created new project '{args.name}' saved to {args.output}")
        except Exception as e:
            print(f"Error creating project: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "ingest":
        try:
            if not os.path.exists(args.video_path):
                print(f"Error: Video file not found: {args.video_path}", file=sys.stderr)
                sys.exit(1)

            settings = {"threshold": args.threshold, "min_scene_len": args.min_scene_len}
            cache_key = get_cache_key(args.video_path, settings)
            cached_segments = get_cached_result("logs/cache", cache_key)

            if cached_segments is not None:
                print("Using cached ingestion result.")
                segments_data = cached_segments
            else:
                segments_data = ingest_video(
                    args.video_path,
                    threshold=args.threshold,
                    min_scene_len=args.min_scene_len
                )
                set_cached_result("logs/cache", cache_key, segments_data)

            if os.path.exists(args.out):
                proj = load_project(args.out)
            else:
                proj = Project(name="recap_project", source_type="anime", source_files=[args.video_path])

            proj.segments = []
            from core.project import Segment, Visual, Dialogue, Audio
            for s in segments_data:
                v = Visual(**s["visual"])
                d = [Dialogue(**dg) for dg in s["dialogue"]]
                a = Audio(**s["audio"])
                seg = Segment(
                    id=s["id"],
                    visual=v,
                    dialogue=d,
                    analysis=s["analysis"],
                    narration=s["narration"],
                    word_budget=s["word_budget"],
                    audio=a,
                    characters=s["characters"],
                    hook_score=s["hook_score"],
                    user_edited=s["user_edited"]
                )
                proj.add_segment(seg)

            save_project(proj, args.out)
            print(f"Ingested {len(proj.segments)} segments into {args.out}:")
            for seg in proj.segments:
                print(f"ID: {seg.id}, Start: {seg.visual.start}s, End: {seg.visual.end}s")

        except Exception as e:
            print(f"Error during ingest: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "run-comic":
        try:
            if not os.path.exists(args.comic_folder):
                print(f"Error: Comic folder not found: {args.comic_folder}", file=sys.stderr)
                sys.exit(1)

            print("Step 1/4: Slicing comic panels from folder...")
            segments_data = ingest_comic_folder(args.comic_folder)
            proj = Project(name="comic_recap", source_type="comic", source_files=[args.comic_folder])
            from core.ai.characters import apply_character_bible
            apply_character_bible(proj, series=args.series,
                                  spec=args.characters)
            if args.series:
                proj.name = args.series
            proj.settings["voice_profile"] = {
                "provider": "edge",
                "voice": "en-US-AvaMultilingualNeural",
                "rate": "-2%",
                "pitch": "+0Hz",
                "style": "conversational",
                "master": True,
            }
            page_files = sorted(
                name for name in os.listdir(args.comic_folder)
                if os.path.splitext(name)[1].lower()
                in (".png", ".jpg", ".jpeg", ".webp"))
            if page_files:
                from core.ingest_comic import comic_video_settings
                proj.settings.update(comic_video_settings(
                    os.path.join(args.comic_folder, page_files[0]),
                    aspect=args.aspect))
            from core.project import Segment, Visual, Dialogue, Audio
            for s in segments_data:
                v = Visual(**s["visual"])
                d = [Dialogue(**dg) for dg in s["dialogue"]]
                a = Audio(**s["audio"])
                seg = Segment(id=s["id"], visual=v, dialogue=d, analysis=s["analysis"], narration=s["narration"], word_budget=s["word_budget"], audio=a, characters=s["characters"], hook_score=s["hook_score"], user_edited=s["user_edited"])
                proj.add_segment(seg)
            save_project(proj, args.project_out)
            print(f"Sliced {len(proj.segments)} total panels across comic pages.")

            print("Step 2/4: Analyzing panels and generating narration...")
            provider = get_provider(args.provider, args.model)
            from core.ai.vision import analyze_comic_panel
            for seg in proj.segments:
                analysis, characters = analyze_comic_panel(seg, proj, provider)
                if analysis.strip():
                    seg.analysis = analysis.strip()
                seg.characters = characters
                print(f"  analyzed panel {seg.id}/{len(proj.segments)}")
            from core.ai.story_bible import generate_story_bible
            generate_story_bible(proj, provider)
            generate_story_outline(proj, provider)
            from core.ai.story_plan import generate_story_plan
            generate_story_plan(proj, provider)
            save_project(proj, args.project_out)
            proj = generate_segment_narration(proj, provider)
            save_project(proj, args.project_out)

            print("Step 3/4: Synthesizing voice and measuring duration...")
            asyncio.run(process_segment_audio_and_timing(proj, provider))
            from core.ai.script import _clean_narration
            for seg in proj.segments:
                seg.narration = _clean_narration(seg.narration)
            for seg in proj.segments:
                if seg.audio.duration:
                    seg.visual.end = seg.visual.start + max(
                        0.5, float(seg.audio.duration) + 0.12)
            save_project(proj, args.project_out)

            print("Step 4/4: Rendering comic video with Ken Burns pan/zoom effect...")
            render_comic_video(proj, args.out)

            print(f"\nComic pipeline complete! Final video rendered to {args.out}")
        except Exception as e:
            print(f"Error during comic pipeline: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "transcribe":
        try:
            if not os.path.exists(args.project_path):
                print(f"Error: Project file not found: {args.project_path}", file=sys.stderr)
                sys.exit(1)

            proj = load_project(args.project_path)
            if not proj.source_files:
                print("Error: Project has no source files.", file=sys.stderr)
                sys.exit(1)

            video_path = proj.source_files[0]
            if not os.path.exists(video_path):
                print(f"Error: Source video file not found: {video_path}", file=sys.stderr)
                sys.exit(1)

            settings = {"model": args.model, "device": args.device, "compute_type": args.compute_type}
            cache_key = get_cache_key(video_path, settings)
            cached_dialogues = get_cached_result("logs/cache", cache_key)

            if cached_dialogues is not None:
                print("Using cached transcription result.")
                dialogues = cached_dialogues
            else:
                dialogues = transcribe_video(
                    video_path,
                    model_size=args.model,
                    device=args.device,
                    compute_type=args.compute_type
                )
                set_cached_result("logs/cache", cache_key, dialogues)

            attach_dialogue_to_segments(proj.segments, dialogues)
            ensure_timeline(proj)
            save_project(proj, args.project_path)

            print(f"Transcribed and attached dialogue to project segments:")
            for seg in proj.segments:
                dlg_texts = [d.text for d in seg.dialogue]
                print(f"Segment ID {seg.id} ({seg.visual.start}s - {seg.visual.end}s): {dlg_texts}")

        except Exception as e:
            print(f"Error during transcription: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "script":
        try:
            if not os.path.exists(args.project_path):
                print(f"Error: Project file not found: {args.project_path}", file=sys.stderr)
                sys.exit(1)

            proj = load_project(args.project_path)
            from core.ai.characters import apply_character_bible
            apply_character_bible(proj, series=args.series,
                                  spec=args.characters)
            provider = get_provider(args.provider, args.model)

            proj = generate_segment_narration(proj, provider)
            save_project(proj, args.project_path)

            print(f"Generated narration script for project '{proj.name}':")
            for seg in proj.segments:
                word_count = len(seg.narration.split())
                print(f"\nSegment ID {seg.id} (Budget: {seg.word_budget} words | Actual: {word_count} words):")
                print(f"Narration: {seg.narration}")
            print(f"\nStory So Far: {proj.story_so_far}")

        except Exception as e:
            print(f"Error during script generation: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "voice":
        try:
            if not os.path.exists(args.project_path):
                print(f"Error: Project file not found: {args.project_path}", file=sys.stderr)
                sys.exit(1)

            proj = load_project(args.project_path)
            llm_provider = None
            try:
                llm_provider = get_provider(args.provider, args.model)
            except Exception:
                pass

            report = asyncio.run(process_segment_audio_and_timing(proj, llm_provider))
            save_project(proj, args.project_path)

            print("\nVoice Synthesis & Timing Fit Report:")
            print(f"{'Segment ID':<12} | {'Clip Duration':<15} | {'Audio Duration':<15} | {'Strategy Used':<25}")
            print("-" * 75)
            for r in report:
                print(f"{r['id']:<12} | {r['clip_duration']:<15} | {r['audio_duration']:<15} | {r['strategy']:<25}")

        except Exception as e:
            print(f"Error during voice synthesis: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "render":
        try:
            if not os.path.exists(args.project_path):
                print(f"Error: Project file not found: {args.project_path}", file=sys.stderr)
                sys.exit(1)

            proj = load_project(args.project_path)
            if getattr(args, "captions", None):
                proj.settings["caption_mode"] = args.captions
                ensure_timeline(proj)
            if getattr(args, "frame_fill", None):
                proj.settings["frame_fill"] = args.frame_fill
            if getattr(args, "panel_crop", None):
                proj.settings["panel_crop"] = True
                ensure_timeline(proj)
            _canonical_render(proj, args.out)
            save_project(proj, args.project_path)
            print(f"Successfully rendered final video to {args.out}")

        except Exception as e:
            print(f"Error during render: {e}", file=sys.stderr)
            detail = getattr(e, "stderr", "")
            if detail:
                print(detail, file=sys.stderr)
            sys.exit(1)

    elif args.command == "shorts":
        try:
            if not os.path.exists(args.project_path):
                print(f"Error: Project file not found: {args.project_path}", file=sys.stderr)
                sys.exit(1)

            proj = load_project(args.project_path)
            provider = get_provider(args.provider, args.model)

            files = render_shorts(proj, mode=args.mode, count=args.count, output_dir=args.out, llm_provider=provider)
            print(f"\nSuccessfully generated {len(files)} vertical shorts files in {args.out}:")
            for f in files:
                print(f" - {f}")

        except Exception as e:
            print(f"Error during shorts generation: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "thumbnails":
        try:
            if not os.path.exists(args.project_path):
                print(f"Error: Project file not found: {args.project_path}", file=sys.stderr)
                sys.exit(1)

            proj = load_project(args.project_path)
            provider = get_provider(args.provider, args.model)

            files = compose_thumbnails(proj, output_dir=args.out, llm_provider=provider)
            print(f"\nSuccessfully generated {len(files)} thumbnails in {args.out}:")
            for f in files:
                size_kb = os.path.getsize(f) / 1024
                print(f" - {f} ({size_kb:.1f} KB)")

        except Exception as e:
            print(f"Error during thumbnail generation: {e}", file=sys.stderr)
            sys.exit(1)

    elif args.command == "run-all":
        try:
            if not os.path.exists(args.video_path):
                print(f"Error: Video file not found: {args.video_path}", file=sys.stderr)
                sys.exit(1)

            print("Step 1/5: Ingesting video...")
            segments_data = ingest_video(args.video_path)
            proj = Project(name="recap_full", source_type="anime",
                           source_files=[args.video_path])
            proj.settings["caption_mode"] = args.captions
            proj.settings["frame_fill"] = args.frame_fill
            proj.settings["panel_crop"] = not args.no_panel_crop
            proj.settings["caption_avoid_source"] = True
            proj.settings["auto_duck"] = True
            from core.project import Segment, Visual, Dialogue, Audio
            for s in segments_data:
                v = Visual(**s["visual"])
                d = [Dialogue(**dg) for dg in s["dialogue"]]
                a = Audio(**s["audio"])
                seg = Segment(id=s["id"], visual=v, dialogue=d, analysis=s["analysis"], narration=s["narration"], word_budget=s["word_budget"], audio=a, characters=s["characters"], hook_score=s["hook_score"], user_edited=s["user_edited"])
                proj.add_segment(seg)
            save_project(proj, args.project_out)

            print("Step 2/5: Transcribing video...")
            dialogues = transcribe_video(args.video_path)
            attach_dialogue_to_segments(proj.segments, dialogues)
            save_project(proj, args.project_out)

            print("Step 3/5: Generating LLM narration script...")
            provider = get_provider(args.provider, args.model)
            proj = generate_segment_narration(proj, provider)
            save_project(proj, args.project_out)

            print("Step 4/5: Synthesizing voice and applying timing fit...")
            asyncio.run(process_segment_audio_and_timing(proj, provider))
            proj.settings["director_pass"] = True
            director = apply_director_pass(proj)
            print(
                "Director hook: segment "
                f"{director.get('hook_segment_id')} "
                f"({director.get('hook_score')})")
            save_project(proj, args.project_out)

            print("Step 5/5: Rendering canonical editor timeline...")
            ensure_timeline(proj)
            save_project(proj, args.project_out)
            _canonical_render(proj, args.out)

            print(f"\nPipeline complete! Final video rendered to {args.out}")
        except Exception as e:
            print(f"Error during run-all pipeline: {e}", file=sys.stderr)
            detail = getattr(e, "stderr", "")
            if detail:
                print(detail, file=sys.stderr)
            sys.exit(1)

    elif args.command == "explain-video":
        try:
            if not os.path.exists(args.input):
                print(f"Error: Video file not found: {args.input}",
                      file=sys.stderr)
                sys.exit(1)
            from core.explainer import ExplainerOptions, explain_video
            target = args.target_seconds
            if args.target_minutes > 0:
                target = args.target_minutes * 60.0
            elif args.ratio > 0:
                from core.ffmpeg_utils import probe
                target = max(10.0, float(
                    probe(args.input).get("duration") or 0.0) * args.ratio)
            aspects = (["16:9", "9:16"] if args.aspect == "both"
                       else [args.aspect])
            options = ExplainerOptions(
                target_seconds=target, aspects=aspects,
                series=args.series, characters=args.characters,
                provider=args.provider, model=args.model,
                vision=not args.no_vision,
                allow_ungrounded=args.allow_ungrounded,
                vision_width=args.vision_width,
                vision_montage=args.vision_montage,
                frames_per_beat=args.frames_per_beat,
                vision_limit=args.vision_limit or None,
                transcribe=not args.no_transcribe,
                whisper_model=args.whisper_model, language=args.language,
                original_audio=args.original_audio, bgm=args.bgm,
                vertical_mode=args.vertical_mode,
                tts_provider=args.tts_provider, voice=args.voice,
                use_cache=not args.no_cache,
                resume_script=not args.no_cache,
                quality=args.quality,
                max_repair_rounds=args.max_repair_rounds,
                judge_model=args.judge_model,
                consensus=not args.no_consensus,
                consensus_model=args.consensus_model,
                min_confidence=args.min_confidence,
                clip_verify=not args.no_clip,
                mode=args.mode,
                synopsis=args.synopsis,
                plan_only=args.plan_only,
                approved_plan=args.approved_plan,
                candidate_keep=args.candidate_keep,
                event_graph=not args.no_event_graph,
                temporal=not args.no_temporal,
                temporal_vision=not args.no_temporal_vision)

            def _progress(stage, frac, message):
                print(f"[{stage} {frac * 100:5.1f}%] {message}",
                      flush=True)

            result = explain_video(args.input, args.out_dir, options,
                                   progress=_progress)
            report = result.report
            print(f"\nExplainer complete: {report['shots_found']} shots, "
                  f"{len(report['beats'])} beats, "
                  f"{report['final_duration']:.1f}s final")
            for beat in report["beats"]:
                shots = beat.get("shots") or [beat]
                print(f"  beat {beat['beat'] + 1} [{beat['role']}] "
                      f"{len(shots)} shots "
                      f"events={','.join(beat.get('event_ids', []))}"
                      f": {beat['narration']}")
            for output in result.outputs:
                print(f"  video: {output['path']}")
            print(f"  project (Assemble): {result.project_path}")
            print(f"  report: {result.report_path}")
            quality = report.get("quality", {})
            final_q = quality.get("final") or {}
            if final_q:
                print(f"\nQuality: {final_q['overall']:.2f}/10 "
                      f"({'PUBLISHABLE - gates pass' if final_q['publishable'] else 'NOT publishable'})")
                for dim, score in final_q["scores"].items():
                    print(f"  {dim}: {score:.1f}")
                for iteration in quality.get("iterations", []):
                    print(f"  round {iteration['round']}: "
                          f"{iteration['overall']:.2f}/10, "
                          f"{iteration['critical']} critical")
                for flaw in final_q["flaws"][:8]:
                    print(f"  [{flaw['severity']}] {flaw['dimension']}"
                          f": {flaw['message']}")
            for warning in report["warnings"]:
                print(f"  warning: {warning}")
        except Exception as e:
            print(f"Error during explain-video: {e}", file=sys.stderr)
            sys.exit(1)

if __name__ == "__main__":
    main()
