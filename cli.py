#!/usr/bin/env python3
"""CLI entry point for Anime AI Studio."""
import argparse
import os
import sys
import logging
from core.project import Project, save_project, load_project
from core.ingest_video import ingest_video
from core.cache import get_cache_key, get_cached_result, set_cached_result

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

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

            # Try cache first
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

            # Load or create project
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

if __name__ == "__main__":
    main()
