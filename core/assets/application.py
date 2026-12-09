"""Apply registered asset-pack items to a timeline."""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from core.assets.schema import AssetDefinition
from core.editor.model import Timeline, TimelineClip


def _video_clips(timeline: Timeline):
    return sorted(
        (clip for clip in timeline.clips if clip.role == "video"),
        key=lambda clip: (clip.track, clip.start, clip.id))


def _media_type(path: str) -> str:
    if path.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        return "image"
    return "video"


def apply_asset(timeline: Timeline, asset: AssetDefinition, at: float = 0.0,
                duration: Optional[float] = None,
                params: Optional[Dict[str, Any]] = None) -> str:
    """Apply one pack item and return a short status string."""
    values = dict(asset.item.get("render", {}))
    values.update(params or {})
    length = max(0.1, float(duration or values.get("duration")
                            or asset.duration))
    start = max(0.0, float(at))
    if asset.type == "title":
        text = str(values.get("text", asset.name))
        title = {
            "font_size": int(values.get("font_size", 54)),
            "position": str(values.get("position", "bottom")),
            "color": str(values.get("color", "#FFFFFF")),
        }
        clip = TimelineClip(
            "", start, length, track=3, media_type="caption", role="caption",
            name="Title", text=text, effects={"title_style": title})
        clip.asset_id = asset.id
        clip.asset_params = dict(values)
        timeline.add(clip)
        return f"added title {asset.name} at {start:.2f}s"
    if asset.type == "transition":
        videos = _video_clips(timeline)
        target = next((clip for clip in videos if clip.start <= start + 0.05
                       and clip.end > start), None)
        if target is None and videos:
            target = videos[0]
        if target is None:
            raise ValueError("No video clip for a transition.")
        target.transition = max(0.05, length)
        target.transition_style = str(
            values.get("style", values.get("xfade", "fade")))
        return f"applied {asset.name} to clip {target.id}"
    if asset.type in ("overlay", "sticker"):
        path = asset.file("entry")
        if not path or not os.path.exists(path):
            raise FileNotFoundError(f"Overlay asset missing: {path}")
        clip = TimelineClip(
            path, start, length, track=1, media_type=_media_type(path),
            role="video", name=str(values.get("name", asset.name)),
            opacity=float(values.get("opacity", 0.9)),
            blend_mode=str(values.get("blend_mode", "normal")))
        clip.asset_id = asset.id
        clip.asset_params = dict(values)
        timeline.add(clip)
        return f"added overlay {asset.name} at {start:.2f}s"
    if asset.type == "lut":
        path = asset.file("entry")
        if not path or not os.path.exists(path):
            raise FileNotFoundError(f"LUT file missing: {path}")
        changed = 0
        for clip in _video_clips(timeline):
            if clip.track != 0:
                continue
            clip.effects["lut_path"] = path
            changed += 1
        return f"applied LUT {asset.name} to {changed} clip(s)"
    if asset.type == "effect":
        changed = 0
        numeric = {key: float(value) for key, value in values.items()
                   if isinstance(value, (int, float))}
        for clip in _video_clips(timeline):
            if clip.track != 0:
                continue
            clip.effects.update(numeric)
            changed += 1
        return f"applied effect {asset.name} to {changed} clip(s)"
    if asset.type == "audio":
        path = asset.file("entry")
        if not path or not os.path.exists(path):
            raise FileNotFoundError(f"Audio asset missing: {path}")
        clip = TimelineClip(
            path, start, length, track=2, media_type="audio", role="audio",
            name=str(values.get("name", asset.name)),
            audio_bus=str(values.get("bus", "effects")),
            volume=float(values.get("volume", 0.5)))
        clip.asset_id = asset.id
        clip.asset_params = dict(values)
        timeline.add(clip)
        return f"added audio {asset.name} at {start:.2f}s"
    raise ValueError(f"Unsupported asset type: {asset.type}")
