"""UI-independent pipeline task orchestration."""
from __future__ import annotations
from core.paths import data_dir

import asyncio
import os
from typing import Any, Callable, Optional

from core.ai.analysis import analyze_segments
from core.ai.scene_facts import generate_scene_facts
from core.ai.script import (
    _clean_narration, generate_segment_narration, generate_story_outline,
    get_provider, rewrite_segment_narration,
)
from core.ai.script_critic import critique_script
from core.ai.seo import generate_seo_metadata
from core.ai.story_bible import generate_story_bible
from core.ai.story_plan import generate_story_plan
from core.audio.mixer import process_segment_audio_and_timing
from core.director import apply_director_pass
from core.editor.project_sync import ensure_timeline
from core.ingest_sources import ingest_project_sources
from core.pipeline.render import render_project_video
from core.project import save_project, Project
from core.render.shorts import render_shorts
from core.thumbnails.compose import compose_thumbnails


def _provider(project: Project):
    name = str(project.settings.get("llm") or "ollama").lower()
    if name == "mock" and not project.settings.get("allow_mock_provider"):
        raise ValueError(
            "The mock AI provider is for testing only and would produce "
            "canned narration. Choose Ollama (local, free) or a "
            "bring-your-own-key provider in Settings.")
    key_names = {
        "anthropic": ("anthropic_key", "anthropic_api_key"),
        "openai": ("openai_key", "openai_api_key"),
        "openrouter": ("openrouter_key", "openrouter_api_key"),
        "deepseek": ("deepseek_key", "deepseek_api_key"),
        "gemini": ("gemini_key", "gemini_api_key", "google_api_key"),
        "omniroute": ("omniroute_api_key", "omniroute_key"),
        "openai-compatible": ("openai_compatible_key",),
        "openai_compatible": ("openai_compatible_key",),
    }
    api_key = next(
        (project.settings.get(key) for key in key_names.get(name, ())
         if project.settings.get(key)),
        None,
    )
    return get_provider(
        name,
        model=project.settings.get("model"),
        base_url=project.settings.get("api_base_url"),
        api_key=api_key)


def run_task(project: Project, task_type: str,
             extra_arg: Any = None, project_path: str = "project.json",
             progress: Optional[Callable[[float], None]] = None,
             cancel_event=None) -> str:
    """Run one pipeline task and return the completion message."""
    def prog(value: float) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Task cancelled")
        if progress:
            progress(value)

    if task_type == "recap_batch":
        from core.storycore.continuous import run_continuous
        from pathlib import Path as _Path
        folder = _Path(str(extra_arg or ""))
        videos = sorted(path for path in folder.iterdir()
                        if path.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")) if folder.is_dir() else []
        if not videos:
            raise ValueError("No videos found in batch folder.")
        provider = _provider(project)
        ok, failed = [], []
        for index, video in enumerate(videos):
            prog(5 + 90 * index / len(videos))
            try:
                result = run_continuous(
                    str(video), provider,
                    os.path.join(data_dir(), "storycore_batch/" + str(video.stem)))
                ok.append(result.get("video", ""))
            except Exception as exc:
                failed.append(f"{video.name}: {exc}")
        prog(100.0)
        return (f"Batch complete: {len(ok)} ok, {len(failed)} failed. "
                + ("; ".join(failed[:3])))

    if task_type == "recap_full":
        from core.storycore.continuous import run_continuous
        source = str(extra_arg or (project.source_files[0] if project.source_files else ""))
        if not source:
            raise ValueError("Full recap requires a source video.")
        prog(5.0)
        provider = _provider(project)
        result = run_continuous(source, provider,
                                extra_arg if isinstance(extra_arg, dict) else
                                os.path.join(data_dir(), "storycore_pipeline"))
        prog(100.0)
        return f"Continuous recap: {result.get('video', '')}"

    if task_type == "long":
        if not project.segments:
            ingest_project_sources(project, prog)
            save_project(project, project_path)
        prog(10.0)
        if any(seg.visual.type == "clip" and seg.visual.file
               for seg in project.segments):
            from core.transcribe import transcribe_project_segments
            transcribe_project_segments(project)
        prog(40.0)
        provider = _provider(project)
        if any(not seg.analysis.strip() for seg in project.segments):
            analyze_segments(project, provider, prog)
        if not project.settings.get("story_outline"):
            generate_story_outline(project, provider)
        if not project.settings.get("story_plan"):
            generate_story_plan(project, provider)
        generate_segment_narration(project, provider)
        for segment in project.segments:
            segment.narration = _clean_narration(segment.narration)
        prog(70.0)
        asyncio.run(process_segment_audio_and_timing(project, provider))
        apply_director_pass(project)
        ensure_timeline(project)
        prog(90.0)
        out_path = extra_arg or "out.mp4"
        render_project_video(project, out_path, on_progress=lambda v: prog(90.0 + v * 0.09), cancel_event=cancel_event)
        save_project(project, project_path)
        prog(100.0)
        return f"Long video successfully rendered to {out_path}"

    if task_type == "ingest":
        count = ingest_project_sources(project, prog)
        ensure_timeline(project)
        save_project(project, project_path)
        prog(100.0)
        return (f"Ingested {count} segments from "
                f"{len(project.source_files)} sources")

    if task_type == "transcribe":
        if not project.segments:
            ingest_project_sources(project, prog)
        prog(20.0)
        from core.transcribe import transcribe_project_segments
        transcribe_project_segments(project, prog)
        ensure_timeline(project)
        save_project(project, project_path)
        prog(100.0)
        return f"Transcribed {len(project.segments)} segments"

    if task_type in ("analyze", "outline", "script"):
        if not project.segments:
            ingest_project_sources(project, prog)
            save_project(project, project_path)
        provider = _provider(project)
        if task_type == "analyze":
            analyze_segments(project, provider, prog)
            project.settings["script_approved"] = False
            save_project(project, project_path)
            prog(100.0)
            return f"Analyzed {len(project.segments)} story beats"
        prog(20.0)
        if any(not seg.analysis.strip() for seg in project.segments):
            analyze_segments(project, provider, prog)
        if not project.settings.get("story_bible"):
            generate_story_bible(project, provider)
        if not project.settings.get("story_outline"):
            generate_story_outline(project, provider)
        if not project.settings.get("story_plan"):
            generate_story_plan(project, provider)
        project.settings["script_approved"] = False
        if task_type == "outline":
            save_project(project, project_path)
            prog(100.0)
            return "Story brief generated"
        prog(45.0)
        generate_segment_narration(project, provider)
        save_project(project, project_path)
        prog(100.0)
        return f"Narration written for {len(project.segments)} segments"

    if task_type == "bible":
        if not project.segments:
            ingest_project_sources(project, prog)
        prog(15.0)
        generate_story_bible(project, _provider(project))
        save_project(project, project_path)
        prog(100.0)
        return "Story bible generated"

    if task_type == "facts":
        if not project.segments:
            ingest_project_sources(project, prog)
        count = generate_scene_facts(project, _provider(project), prog)
        save_project(project, project_path)
        prog(100.0)
        return f"Extracted structured facts for {count} scene(s)"

    if task_type == "critic":
        if not project.segments:
            raise ValueError("No segments to critique.")
        issues = critique_script(project, _provider(project))
        save_project(project, project_path)
        prog(100.0)
        return f"Script critique found {len(issues)} issue(s)"

    if task_type == "rewrite":
        if not isinstance(extra_arg, dict):
            raise ValueError("Rewrite requires segment ids and feedback.")
        count = rewrite_segment_narration(
            project, _provider(project),
            extra_arg.get("ids", []), extra_arg.get("feedback", ""))
        save_project(project, project_path)
        prog(100.0)
        return f"Rewrote {count} segment(s)"

    if task_type == "voice":
        if not project.segments:
            raise ValueError("No segments. Generate a script first.")
        if not project.settings.get("script_approved"):
            raise ValueError(
                "Approve the script in Script Studio before generating voice.")
        prog(30.0)
        # TTS must not depend on an LLM key. The mixer has its own timing
        # fallback; only pass a provider when an explicit shorten pass is needed.
        asyncio.run(process_segment_audio_and_timing(
            project, None,
            on_progress=lambda value: prog(30.0 + value * 0.6),
            parallel=True))
        apply_director_pass(project)
        ensure_timeline(project)
        save_project(project, project_path)
        prog(100.0)
        return "Voice track generated and fitted"

    if task_type == "render_only":
        if not project.segments:
            raise ValueError("No segments to render.")
        out_path = extra_arg or "out.mp4"
        render_project_video(
            project, out_path,
            on_progress=lambda v: prog(30.0 + v * 0.65),
            cancel_event=cancel_event)
        save_project(project, project_path)
        prog(100.0)
        return f"Rendered {out_path}"

    if task_type == "shorts":
        prog(20.0)
        out_dir = extra_arg or "shorts_out"
        render_shorts(
            project, mode="highlights", count=3, output_dir=out_dir,
            llm_provider=_provider(project))
        prog(100.0)
        return f"Shorts rendered to {out_dir}"

    if task_type == "thumbnails":
        prog(20.0)
        out_dir = extra_arg or "thumbs_out"
        files = compose_thumbnails(
            project, output_dir=out_dir, llm_provider=_provider(project))
        rel_files = [os.path.relpath(item, os.getcwd()) for item in files]
        project.thumbnails = rel_files
        if rel_files and not project.selected_thumbnail:
            project.selected_thumbnail = rel_files[0]
        save_project(project, project_path)
        prog(100.0)
        return f"Thumbnails generated in {out_dir}"

    if task_type == "seo":
        prog(30.0)
        seo = generate_seo_metadata(project, _provider(project))
        project.settings["seo_title"] = seo.get("title", "")
        project.settings["seo_description"] = seo.get("description", "")
        project.settings["seo_tags"] = ", ".join(seo.get("hashtags", []))
        save_project(project, project_path)
        prog(100.0)
        return f"SEO generated for {project.name}"

    raise ValueError(f"Unknown pipeline task: {task_type}")

