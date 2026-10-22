#!/usr/bin/env python3
"""CLI entry point for Anime AI Studio."""
import argparse
import sys
import logging
from core.project import Project, save_project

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

if __name__ == "__main__":
    main()
