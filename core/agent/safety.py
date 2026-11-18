"""Overlay safety checks for captions, titles and watermarks."""
from __future__ import annotations

from typing import Any, Dict, List


def assess_overlays(timeline, width: int = 1080,
                    height: int = 1920) -> Dict[str, Any]:
    issues: List[Dict[str, str]] = []
    overlays = [clip for clip in timeline.clips
                if clip.role == "caption" or clip.media_type == "caption"]
    for index, clip in enumerate(overlays):
        text = str(clip.text or "").strip()
        if not text:
            continue
        style = (getattr(clip, "effects", {}) or {}).get("title_style", {})
        font = max(16, int(style.get("font_size", 54)))
        position = str(style.get("position", "bottom"))
        chars_per_line = max(8, int(width / max(12.0, font * 0.55)))
        lines = max(1, (len(text) + chars_per_line - 1) // chars_per_line)
        block_height = lines * font * 1.25
        if block_height > height * 0.32:
            issues.append({
                "severity": "warning", "code": "caption_height",
                "message": (
                    f"Caption {clip.id} is about {block_height:.0f}px tall "
                    f"({block_height / height * 100:.0f}% of frame)."),
            })
        if len(text) > chars_per_line * 3:
            issues.append({
                "severity": "warning", "code": "caption_overload",
                "message": (
                    f"Caption {clip.id} is {len(text)} characters; "
                    "split it into shorter beats."),
            })
        if position == "center" and font >= 64:
            issues.append({
                "severity": "warning", "code": "center_title_risk",
                "message": (
                    f"Title {clip.id} is centered at {font}px and may cover "
                    "source art or speech bubbles. Prefer lower third."),
            })
        if clip.start <= 0.01 and clip.duration >= 1.0 and font >= 64:
            issues.append({
                "severity": "info", "code": "cold_open_title",
                "message": "Large title card opens the cut; verify the hook.",
            })
        for other in overlays[index + 1:]:
            if clip.start < other.end and other.start < clip.end:
                issues.append({
                    "severity": "warning", "code": "caption_collision",
                    "message": (
                        f"Captions {clip.id} and {other.id} overlap in time."),
                })
                break
    return {
        "width": width,
        "height": height,
        "overlay_count": len(overlays),
        "issues": issues,
    }
