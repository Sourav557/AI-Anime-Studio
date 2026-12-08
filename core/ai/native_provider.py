"""Native offline edit director.

This is deliberately not an LLM. It is our own deterministic planner over the
same typed timeline tools used by the AI agent. It provides an offline fallback,
a reproducible baseline for A/B tests, and a place to apply learned weights
without a provider.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from core.ai.base import LLMProvider


CAPTION_WORDS = ("caption", "subtitle")
TITLE_WORDS = ("title", "card")
HOOK_WORDS = ("hook", "opening", "tighten", "faster", "pace")
SLOW_WORDS = ("slow", "longer", "hold")
REFUSE_WORDS = ("wipe", "speed ramp", "flash", "shake")


def _target_seconds(prompt: str) -> float | None:
    match = re.search(
        r"(?:under|below|less than|shorter than)\s+(\d+(?:\.\d+)?)\s*"
        r"(?:s|sec|secs|second|seconds)", prompt.lower())
    if not match:
        return None
    try:
        return max(5.0, float(match.group(1)))
    except ValueError:
        return None


def _weight(context: Dict[str, Any], skill_id: str) -> float:
    for item in (context.get("skills") or {}).get("top", []):
        if item.get("id") == skill_id:
            try:
                return float(item.get("weight", 1.0))
            except (TypeError, ValueError):
                return 1.0
    return 1.0


class NativeEditorProvider(LLMProvider):
    """Deterministic local director with no network or key requirement."""

    name = "native"

    def __init__(self):
        self.last_plan: Dict[str, Any] = {}

    def plan_edit(self, prompt: str, context: Dict[str, Any]) -> Dict[str, Any]:
        text = (prompt or "").lower()
        clips = [clip for clip in context.get("clips", [])
                 if clip.get("track") == 0 and clip.get("role") == "video"]
        captions = [clip for clip in context.get("clips", [])
                    if clip.get("role") == "caption"]
        audio = [clip for clip in context.get("clips", [])
                 if clip.get("role") == "audio"]
        steps: List[Dict[str, Any]] = []
        notes: List[str] = []
        style = context.get("style") or {}
        visual = context.get("visual") or {}
        frame_signals = {
            int(item.get("clip_id")): item
            for item in visual.get("frames", [])
            if isinstance(item, dict) and item.get("clip_id") is not None
        }
        reactions = visual.get("reaction_candidates", [])
        fast = str(style.get("pace", "")).lower() in ("fast", "quick")
        hook_weight = _weight(context, "hook")
        rhythm_weight = _weight(context, "rhythm")

        creative_note = ""
        if any(word in text for word in ("wipe", "transition")):
            for clip in clips[:4]:
                steps.append({
                    "tool": "set_transition",
                    "args": {"clip_id": clip["clip_id"], "duration": 0.3,
                             "style": "fade"},
                })
            creative_note = "added restrained wipes on four key shots"
        elif any(word in text for word in ("speed ramp", "ramp", "energy")):
            for clip in clips[:4]:
                speed = 1.1 if clip in clips[:2] else 1.0
                steps.append({
                    "tool": "set_speed",
                    "args": {"clip_id": clip["clip_id"], "speed": speed},
                })
            creative_note = "added bounded speed changes on four shots"
        elif any(word in text for word in SLOW_WORDS) and not any(
                word in text for word in ("tighten", "shorter", "faster")):
            for clip in clips[:4]:
                steps.append({
                    "tool": "set_speed",
                    "args": {"clip_id": clip["clip_id"], "speed": 0.92},
                })
            creative_note = "slowed four shots by a safe 8 percent"

        # Hook: trim the first picture shot if it is long and the editor has
        # learned to value a fast hook.
        if clips and (hook_weight > 1.05 or any(
                word in text for word in HOOK_WORDS)):
            first = clips[0]
            duration = float(first.get("duration", 0.0))
            first_visual = frame_signals.get(int(first.get("clip_id", 0)), {})
            if duration > 2.8 and (
                    float(first_visual.get("face_ratio", 0.0)) < 0.02
                    or any(word in text for word in HOOK_WORDS)):
                end = round(float(first.get("start", 0.0)) + min(
                    duration * 0.72, max(2.2, duration - 0.8)), 3)
                steps.append({
                    "tool": "trim_clip",
                    "args": {"clip_id": first["clip_id"], "end": end},
                })
                notes.append("trimmed the opening shot")

        # Target duration: remove time from the longest shots first, never
        # below a two-second minimum.
        target = _target_seconds(text)
        target_steps = []
        if target is not None and clips:
            total = sum(float(clip.get("duration", 0.0)) for clip in clips)
            excess = total - target
            huge = excess > total * 0.25
            for clip in ([] if huge else sorted(
                    clips, key=lambda item: (
                        float(frame_signals.get(
                            int(item.get("clip_id", 0)), {}).get(
                                "visual_interest", 0.0)),
                        -float(item.get("duration", 0.0))))):
                if excess <= 0.2:
                    break
                duration = float(clip.get("duration", 0.0))
                if duration <= 2.1:
                    continue
                cut = min(duration - 2.0, excess)
                if cut <= 0.05:
                    continue
                end = round(float(clip.get("start", 0.0))
                            + duration - cut, 3)
                step = {
                    "tool": "trim_clip",
                    "args": {"clip_id": clip["clip_id"], "end": end},
                }
                steps.append(step)
                target_steps.append(step)
                excess -= cut
                notes.append(f"trimmed clip {clip['clip_id']}")

        if target is not None and excess > max(1.0, target * 0.05):
            story = context.get("story_graph") or {}
            protected = set(story.get("protected_ids", []))
            importance = {
                int(beat.get("segment_id")): float(
                    beat.get("importance", 0.0))
                for beat in story.get("beats", [])
                if beat.get("segment_id") is not None}
            candidates = []
            for clip in clips:
                segment_id = clip.get("segment_id")
                if segment_id is None:
                    continue
                if int(segment_id) in protected:
                    continue
                signal = frame_signals.get(int(clip.get("clip_id", 0)), {})
                if float(signal.get("face_ratio", 0.0)) > 0.02:
                    continue
                candidates.append((importance.get(int(segment_id), 0.0),
                                   -float(clip.get("duration", 0.0)),
                                   clip, int(segment_id)))
            if not candidates:
                # Explicit duration targets may require removing face-bearing
                # beats. Keep the two strongest story beats and choose the rest
                # by lowest importance.
                keep = set(sorted(
                    importance, key=lambda key: -importance[key])[:2])
                candidates = [
                    (importance.get(int(clip.get("segment_id")), 0.0),
                     -float(clip.get("duration", 0.0)), clip,
                     int(clip.get("segment_id")))
                    for clip in clips
                    if clip.get("segment_id") is not None
                    and int(clip.get("segment_id")) not in keep]
            for _, _, clip, segment_id in sorted(
                    candidates, key=lambda item: (item[0], item[1])):
                if excess <= max(0.5, target * 0.02):
                    break
                if len(steps) >= 40:
                    break
                step = {"tool": "delete_beat",
                        "args": {"segment_id": segment_id}}
                steps.append(step)
                target_steps.append(step)
                excess -= float(clip.get("duration", 0.0))
                notes.append(f"deleted low-story beat {segment_id}")
        if target is not None and excess > max(1.0, target * 0.05):
            steps = [step for step in steps if step not in target_steps]
            notes.append(
                "target needs more than the 40-step cap; timing unchanged")

        # Captions: add narration from source segments if requested and no
        # caption already covers that time.
        if any(word in text for word in CAPTION_WORDS):
            title_end = max((
                float(clip.get("start", 0.0))
                + float(clip.get("duration", 0.0))
                for clip in captions
                if str(clip.get("name", "")).lower() == "title"), default=0.0)
            if not title_end and any(word in text for word in TITLE_WORDS):
                title_end = 2.4
            occupied = [(float(clip.get("start", 0.0)),
                         float(clip.get("start", 0.0))
                         + float(clip.get("duration", 0.0)))
                        for clip in captions]
            from core.agent.story_graph import top_beats
            story = context.get("story_graph") or {}
            candidates = top_beats(story, 4) or (
                context.get("segments") or [])[:4]
            if any(word in text for word in ("across", "all", "every")):
                candidates = (context.get("segments") or [])[:30]
            for index, segment in enumerate(candidates):
                narration = str(segment.get("narration", "")).strip()
                if not narration:
                    continue
                start = max(float(segment.get("start", 0.0)),
                            title_end + 0.05 if title_end else 0.0)
                end = float(segment.get("end", start + 2.0))
                next_start = (
                    float(candidates[index + 1].get("start", end))
                    if index + 1 < len(candidates) else end)
                if any(start < b and end > a for a, b in occupied):
                    continue
                duration = min(3.0, max(0.5, end - start),
                               max(0.5, next_start - start - 0.03))
                steps.append({
                    "tool": "add_caption",
                    "args": {"start": round(start + 0.02, 3),
                             "duration": round(duration, 3),
                             "text": narration[:120]},
                })
                occupied.append((start, start + duration))
                notes.append("added source narration caption")
                if len(steps) >= 36:
                    break

        # One restrained title, if explicitly requested and absent.
        if any(word in text for word in TITLE_WORDS):
            if not any(str(clip.get("name", "")).lower() == "title"
                       for clip in captions):
                name = str((context.get("project") or {}).get("name", "Recap"))
                steps.append({
                    "tool": "add_title",
                    "args": {"start": 0.0, "duration": 2.4,
                             "text": name[:80], "preset": "minimal_top"},
                })
                notes.append("added one opening title")

        # Dead-air removal is safe on WAV narration and bounded to three clips.
        if any(word in text for word in ("dead air", "silence", "filler")):
            from pathlib import Path as _Path
            for clip in audio[:3]:
                source = str(clip.get("source_path", ""))
                if not source.lower().endswith(".wav"):
                    continue
                if not _Path(source).is_file():
                    continue
                steps.append({
                    "tool": "auto_trim_silence",
                    "args": {"clip_id": clip["clip_id"],
                             "threshold_db": -40.0, "min_seconds": 0.25},
                })
                notes.append(f"trimmed dead air on {clip['clip_id']}")

        # Audio bus hygiene, no volume guessing.
        for clip in audio:
            if not clip.get("audio_bus"):
                steps.append({
                    "tool": "set_bus",
                    "args": {"clip_id": clip["clip_id"], "bus": "dialogue"},
                })
                notes.append(f"routed audio clip {clip['clip_id']}")

        # A conservative default when the request is otherwise ambiguous:
        # shorten the longest overlong shot if rhythm weight is high.
        if not steps and clips and rhythm_weight > 1.05:
            longest = max(clips, key=lambda item: float(
                item.get("duration", 0.0)))
            duration = float(longest.get("duration", 0.0))
            if duration > 5.0:
                end = round(float(longest.get("start", 0.0))
                            + duration - min(1.0, duration * 0.15), 3)
                steps.append({
                    "tool": "trim_clip",
                    "args": {"clip_id": longest["clip_id"], "end": end},
                })
                notes.append("tightened the longest shot")

        if reactions and not steps:
            ids = ", ".join(str(item.get("clip_id"))
                            for item in reactions[:3])
            notes.append(f"reaction candidates: {ids}")
        if len(steps) > 40:
            notes.append("capped at the 40-step agent limit")
            steps = steps[:40]

        if creative_note:
            notes.append(creative_note)

        plan = {
            "summary": "Native offline edit: " + (
                ", ".join(notes[:5]) if notes else "no safe change"),
            "message": (
                "Native director applied deterministic, sync-safe edits. "
                if steps else
                "Native director found no safe offline change for this request."),
            "steps": steps,
        }
        self.last_plan = plan
        return plan

    def generate_text(self, prompt: str, system_prompt=None) -> str:
        raise RuntimeError(
            "Native offline director is only available in Assemble/Agent. "
            "Choose a real AI provider for script, voice or analysis.")

    def generate_with_images(self, prompt: str, image_paths,
                             system_prompt=None) -> str:
        return self.generate_text(prompt, system_prompt)
