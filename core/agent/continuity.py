"""Multi-episode continuity checks for recap projects."""
from __future__ import annotations

from typing import Any, Dict, List

from core.agent.memory import SeriesMemory


def check_continuity(project, coverage: Dict[str, Any],
                     memory: SeriesMemory, timeline=None) -> Dict[str, Any]:
    issues: List[Dict[str, str]] = []
    current_characters = set(coverage.get("characters", []))
    known_characters = set(memory.data.get("characters", []))
    unknown = sorted(current_characters - known_characters)
    if unknown:
        issues.append({
            "severity": "warning",
            "code": "unknown_characters",
            "message": "Characters not in series memory: "
                       + ", ".join(unknown),
        })
    absent = sorted(known_characters - current_characters)
    if known_characters and absent:
        issues.append({
            "severity": "info",
            "code": "absent_characters",
            "message": "Series characters absent from this episode: "
                       + ", ".join(absent),
        })

    episode_name = str(getattr(project, "name", "") or "").strip()
    episodes = memory.data.get("episodes", [])
    duplicate = next(
        (item for item in episodes
         if str(item.get("name", "")).strip() == episode_name), None)
    if episode_name and duplicate is not None:
        issues.append({
            "severity": "warning",
            "code": "duplicate_episode",
            "message": f"Episode '{episode_name}' already exists in series memory.",
        })

    blocked = memory.blocked_terms()
    text = " ".join(
        f"{clip.text} {clip.name}" for clip in (timeline.clips if timeline else []))
    found = [term for term in blocked if term.lower() in text.lower()]
    if found:
        issues.append({
            "severity": "error",
            "code": "spoiler_leak",
            "message": "Blocked spoiler terms appear in the timeline: "
                       + ", ".join(found),
        })

    if timeline is not None:
        visual = sorted(
            (clip for clip in timeline.clips
             if clip.role == "video" and clip.track == 0),
            key=lambda clip: clip.start)
        gaps = []
        for previous, current in zip(visual, visual[1:]):
            gap = current.start - previous.end
            if gap > 1.0:
                gaps.append({
                    "start": round(previous.end, 2),
                    "duration": round(gap, 2),
                })
        if gaps:
            issues.append({
                "severity": "info",
                "code": "timeline_gaps",
                "message": f"{len(gaps)} gap(s) longer than 1s in the base track.",
            })

    return {
        "series": memory.data.get("series", ""),
        "episode": episode_name,
        "characters_seen": sorted(current_characters),
        "known_characters": sorted(known_characters),
        "issues": issues,
    }
