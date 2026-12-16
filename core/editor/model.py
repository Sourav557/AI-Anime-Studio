"""Native timeline model for the Assemble editor."""
from __future__ import annotations

import copy
import itertools
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set


_clip_ids = itertools.count(1)


@dataclass
class TimelineClip:
    source_path: str
    start: float
    duration: float
    in_point: float = 0.0
    track: int = 0
    name: str = ""
    media_type: str = "video"
    volume: float = 1.0
    id: int = field(default_factory=lambda: next(_clip_ids))
    linked_audio: Optional[str] = None
    original_segment: Optional[object] = None
    role: str = "video"
    text: str = ""
    effects: Dict[str, float] = field(default_factory=dict)
    transition: Optional[float] = None
    transition_style: str = "fade"
    volume_keyframes: List[Dict[str, float]] = field(default_factory=list)
    opacity_keyframes: List[Dict[str, float]] = field(default_factory=list)
    position_keyframes: List[Dict[str, float]] = field(default_factory=list)
    scale_keyframes: List[Dict[str, float]] = field(default_factory=list)
    rotation_keyframes: List[Dict[str, float]] = field(default_factory=list)
    position_x: float = 0.0
    position_y: float = 0.0
    scale: float = 1.0
    rotation: float = 0.0
    opacity: float = 1.0
    speed: float = 1.0
    source_duration: Optional[float] = None
    blend_mode: str = "normal"
    duck: bool = False
    duck_level: float = 0.35
    angles: List[str] = field(default_factory=list)
    angle_index: int = 0
    angle_offsets: List[float] = field(default_factory=list)
    audio_bus: str = "dialogue"
    sequence_id: str = ""
    asset_id: str = ""
    asset_params: Dict[str, Any] = field(default_factory=dict)
    # Inspector (M2): section state, speed-ramp segments, audio params.
    inspector: Dict[str, Any] = field(default_factory=dict)
    speed_segments: List[Dict[str, float]] = field(default_factory=list)
    audio_fade_in: float = 0.0
    audio_fade_out: float = 0.0
    pan: float = 0.0
    denoise: bool = False
    normalize_audio: bool = False

    @property
    def end(self) -> float:
        return self.start + self.duration

    @property
    def out_point(self) -> float:
        # Source-time span: a 2x clip consumes twice the source media.
        # Speed-ramp clips record the exact span in source_duration.
        if self.speed_segments and self.source_duration:
            return self.in_point + float(self.source_duration)
        return self.in_point + self.duration * max(0.05, self.speed)

    def trim_start(self, new_start: float) -> None:
        new_start = max(0.0, min(new_start, self.end - 0.05))
        delta = new_start - self.start
        self.start = new_start
        # Timeline delta maps to source delta through speed.
        self.in_point = max(0.0, self.in_point + delta * max(0.05, self.speed))
        self.duration = max(0.05, self.duration - delta)

    def trim_end(self, new_end: float) -> None:
        new_end = max(self.start + 0.05, new_end)
        self.duration = new_end - self.start

    def split(self, at: float) -> Optional["TimelineClip"]:
        if at <= self.start + 0.05 or at >= self.end - 0.05:
            return None
        right_duration = self.end - at
        right = TimelineClip(
            source_path=self.source_path, start=at, duration=right_duration,
            in_point=self.in_point + (at - self.start) * max(0.05, self.speed), track=self.track,
            name=self.name, media_type=self.media_type, volume=self.volume,
            linked_audio=self.linked_audio, role=self.role, text=self.text,
            effects=dict(self.effects), transition=self.transition,
            transition_style=self.transition_style,
            volume_keyframes=copy.deepcopy(self.volume_keyframes),
            opacity_keyframes=copy.deepcopy(self.opacity_keyframes),
            position_keyframes=copy.deepcopy(self.position_keyframes),
            scale_keyframes=copy.deepcopy(self.scale_keyframes),
            rotation_keyframes=copy.deepcopy(self.rotation_keyframes),
            position_x=self.position_x, position_y=self.position_y,
            scale=self.scale, rotation=self.rotation, opacity=self.opacity,
            speed=self.speed, source_duration=self.source_duration,
            blend_mode=self.blend_mode,
            duck=self.duck, duck_level=self.duck_level,
            angles=list(self.angles), angle_index=self.angle_index,
            angle_offsets=list(self.angle_offsets),
            audio_bus=self.audio_bus, sequence_id=self.sequence_id,
            asset_id=self.asset_id,
            asset_params=copy.deepcopy(self.asset_params),
            inspector=copy.deepcopy(self.inspector),
            speed_segments=copy.deepcopy(self.speed_segments),
            audio_fade_in=self.audio_fade_in,
            audio_fade_out=self.audio_fade_out, pan=self.pan,
            denoise=self.denoise, normalize_audio=self.normalize_audio)
        self.duration = at - self.start
        if self.speed_segments or right.speed_segments:
            # Ramp fractions describe the whole clip; a split would
            # mis-map them, so both halves fall back to average speed.
            self.speed_segments = []
            right.speed_segments = []
            self.source_duration = None
            right.source_duration = None
        return right

    def overlaps(self, other: "TimelineClip") -> bool:
        return self.track == other.track and self.start < other.end and other.start < self.end

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "source_path": self.source_path, "start": self.start,
            "duration": self.duration, "in_point": self.in_point,
            "track": self.track, "name": self.name,
            "media_type": self.media_type, "volume": self.volume,
            "linked_audio": self.linked_audio, "role": self.role,
            "text": self.text, "effects": dict(self.effects),
            "transition": self.transition,
            "transition_style": self.transition_style,
            "volume_keyframes": copy.deepcopy(self.volume_keyframes),
            "opacity_keyframes": copy.deepcopy(self.opacity_keyframes),
            "position_keyframes": copy.deepcopy(self.position_keyframes),
            "scale_keyframes": copy.deepcopy(self.scale_keyframes),
            "rotation_keyframes": copy.deepcopy(self.rotation_keyframes),
            "position_x": self.position_x, "position_y": self.position_y,
            "scale": self.scale, "rotation": self.rotation,
            "opacity": self.opacity, "speed": self.speed,
            "source_duration": self.source_duration,
            "blend_mode": self.blend_mode,
            "duck": self.duck, "duck_level": self.duck_level,
            "angles": list(self.angles), "angle_index": self.angle_index,
            "angle_offsets": list(self.angle_offsets),
            "audio_bus": self.audio_bus, "sequence_id": self.sequence_id,
            "asset_id": self.asset_id,
            "asset_params": copy.deepcopy(self.asset_params),
            "inspector": copy.deepcopy(self.inspector),
            "speed_segments": copy.deepcopy(self.speed_segments),
            "audio_fade_in": self.audio_fade_in,
            "audio_fade_out": self.audio_fade_out,
            "pan": self.pan, "denoise": self.denoise,
            "normalize_audio": self.normalize_audio,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TimelineClip":
        clip = cls(
            source_path=data.get("source_path", ""),
            start=float(data.get("start", 0.0)),
            duration=float(data.get("duration", 1.0)),
            in_point=float(data.get("in_point", 0.0)),
            track=int(data.get("track", 0)),
            name=data.get("name", ""),
            media_type=data.get("media_type", "video"),
            volume=float(data.get("volume", 1.0)),
            linked_audio=data.get("linked_audio"),
            role=data.get("role", "video"),
            text=data.get("text", ""),
            effects=dict(data.get("effects") or {}),
            transition=(None if data.get("transition") is None
                        else float(data.get("transition"))),
            transition_style=data.get("transition_style", "fade"),
            volume_keyframes=copy.deepcopy(
                data.get("volume_keyframes") or []),
            opacity_keyframes=copy.deepcopy(
                data.get("opacity_keyframes") or []),
            position_keyframes=copy.deepcopy(
                data.get("position_keyframes") or []),
            scale_keyframes=copy.deepcopy(
                data.get("scale_keyframes") or []),
            rotation_keyframes=copy.deepcopy(
                data.get("rotation_keyframes") or []),
            position_x=float(data.get("position_x", 0.0) or 0.0),
            position_y=float(data.get("position_y", 0.0) or 0.0),
            scale=float(data.get("scale", 1.0) or 1.0),
            rotation=float(data.get("rotation", 0.0) or 0.0),
            opacity=float(data.get("opacity", 1.0) or 1.0),
            speed=max(0.1, min(4.0, float(data.get("speed", 1.0) or 1.0))),
            source_duration=(float(data["source_duration"])
                             if data.get("source_duration") is not None else None),
            blend_mode=str(data.get("blend_mode", "normal")),
            duck=bool(data.get("duck", False)),
            duck_level=max(0.0, min(1.0, float(
                data.get("duck_level", 0.35) or 0.35))),
            angles=[str(item) for item in data.get("angles", [])],
            angle_index=max(0, int(data.get("angle_index", 0) or 0)),
            angle_offsets=[float(value) for value in
                           data.get("angle_offsets", [])],
            audio_bus=str(data.get("audio_bus", "dialogue") or "dialogue"),
            sequence_id=str(data.get("sequence_id", "") or ""),
            asset_id=str(data.get("asset_id", "") or ""),
            asset_params=copy.deepcopy(data.get("asset_params") or {}),
            inspector=copy.deepcopy(data.get("inspector") or {}),
            speed_segments=copy.deepcopy(
                data.get("speed_segments") or []),
            audio_fade_in=max(0.0, float(
                data.get("audio_fade_in", 0.0) or 0.0)),
            audio_fade_out=max(0.0, float(
                data.get("audio_fade_out", 0.0) or 0.0)),
            pan=max(-1.0, min(1.0, float(data.get("pan", 0.0) or 0.0))),
            denoise=bool(data.get("denoise", False)),
            normalize_audio=bool(data.get("normalize_audio", False)),
        )
        # Preserve clip identity across serialization so agent diffs and
        # undo snapshots compare the same clips, not remove+add noise.
        if data.get("id") is not None:
            try:
                clip.id = int(data["id"])
            except (TypeError, ValueError):
                pass
        return clip


def caption_groups(dialogues, visual_start: float, duration: float,
                   max_words: int = 7, max_chars: int = 42,
                   max_span: float = 2.8):
    """Group word timestamps into readable caption phrases."""
    items = []
    for dialogue in dialogues:
        text = (getattr(dialogue, "text", "") or "").strip()
        if not text:
            continue
        start = max(0.0, float(dialogue.start or 0.0) - visual_start)
        end = max(start + 0.1, float(dialogue.end or start + 0.1) - visual_start)
        if start >= duration:
            continue  # dialogue outside this clip: no negative captions
        items.append((text, start, min(duration, end)))
    items.sort(key=lambda item: item[1])
    groups = []
    current = []
    for item in items:
        candidate = current + [item]
        words = sum(len(part[0].split()) for part in candidate)
        text_len = sum(len(part[0]) + 1 for part in candidate)
        span = candidate[-1][2] - candidate[0][1]
        if current and (words > max_words or text_len > max_chars
                        or span > max_span):
            groups.append(current)
            current = [item]
        else:
            current = candidate
    if current:
        groups.append(current)
    return [
        (group[0][1], group[-1][2],
         " ".join(part[0] for part in group))
        for group in groups
    ]


@dataclass
class Timeline:
    clips: List[TimelineClip] = field(default_factory=list)
    name: str = "Untitled"
    muted_tracks: Set[int] = field(default_factory=set)
    hidden_tracks: Set[int] = field(default_factory=set)
    locked_tracks: Set[int] = field(default_factory=set)
    solo_tracks: Set[int] = field(default_factory=set)
    track_heights: Dict[int, int] = field(default_factory=dict)
    markers: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return max((clip.end for clip in self.clips), default=0.0)

    def slice_range(self, start: float, end: float,
                    include_captions: bool = True) -> "Timeline":
        """Return a copy cropped to [start, end) with times rebased to zero."""
        start = max(0.0, min(float(start), float(end)))
        end = max(start, float(end))
        result = Timeline(
            name=self.name,
            muted_tracks=set(self.muted_tracks),
            hidden_tracks=set(self.hidden_tracks),
            locked_tracks=set(self.locked_tracks),
            solo_tracks=set(self.solo_tracks),
            track_heights=dict(self.track_heights))
        for clip in self.clips:
            if clip.role == "caption" and not include_captions:
                continue
            left = max(clip.start, start)
            right = min(clip.end, end)
            if right - left <= 0.01:
                continue
            item = copy.deepcopy(clip)
            item.start = left - start
            item.duration = right - left
            item.in_point = max(0.0, clip.in_point + (left - clip.start) * max(0.05, clip.speed))
            item.id = next(_clip_ids)
            for attr in ("volume_keyframes", "opacity_keyframes",
                         "position_keyframes", "scale_keyframes"):
                points = []
                for key in getattr(item, attr):
                    absolute = clip.start + float(key.get("time", 0.0))
                    if start <= absolute <= end:
                        shifted = copy.deepcopy(key)
                        shifted["time"] = absolute - start
                        points.append(shifted)
                setattr(item, attr, points)
            result.clips.append(item)
        for marker in self.markers:
            absolute = float(marker.get("time", 0.0))
            if start <= absolute <= end:
                shifted = copy.deepcopy(marker)
                shifted["time"] = absolute - start
                result.markers.append(shifted)
        result._sort()
        return result

    def add(self, clip: TimelineClip) -> TimelineClip:
        self.clips.append(clip)
        self._sort()
        return clip

    def overlap_for(self, clip: TimelineClip, start=None, track=None):
        start = clip.start if start is None else start
        track = clip.track if track is None else track
        candidate_end = start + clip.duration
        for other in self.clips:
            if other.id == clip.id or other.track != track or other.role == "audio":
                continue
            if start < other.end and other.start < candidate_end:
                return other
        return None

    def remove(self, clip_id: int) -> Optional[TimelineClip]:
        for index, clip in enumerate(self.clips):
            if clip.id == clip_id:
                return self.clips.pop(index)
        return None

    def find(self, clip_id: int) -> Optional[TimelineClip]:
        return next((clip for clip in self.clips if clip.id == clip_id), None)

    def split(self, clip_id: int, at: float) -> Optional[TimelineClip]:
        clip = self.find(clip_id)
        if clip is None:
            return None
        right = clip.split(at)
        if right:
            self.add(right)
        return right

    def trim(self, clip_id: int, start: Optional[float] = None,
             end: Optional[float] = None) -> None:
        clip = self.find(clip_id)
        if clip is None:
            return
        if start is not None:
            clip.trim_start(start)
        if end is not None:
            clip.trim_end(end)

    @staticmethod
    def allowed_track(clip: "TimelineClip", track: int) -> int:
        """Track-type rules: captions stay on C1, audio on A1, picture on
        video/overlay tracks. Dragging across types never retypes a clip."""
        track = max(0, int(track))
        if clip.role == "caption" or clip.media_type == "caption":
            return 3
        if clip.role == "audio" or clip.media_type == "audio":
            return 2
        if clip.role == "adjustment":
            # Adjustment layers grade everything below them; they live
            # on overlay tracks only, never the base/audio/caption rows.
            if track in (0, 2, 3):
                return clip.track if clip.track not in (0, 2, 3) else 1
            return track
        if track in (2, 3):
            return clip.track if clip.track not in (2, 3) else 0
        return track

    def move(self, clip_id: int, start: float, track: Optional[int] = None) -> bool:
        clip = self.find(clip_id)
        if clip is None:
            return False
        new_start = max(0.0, start)
        new_track = (clip.track if track is None
                     else self.allowed_track(clip, track))
        if clip.role != "audio" and self.overlap_for(
                clip, new_start, new_track) is not None:
            return False
        clip.start = new_start
        clip.track = new_track
        self._sort()
        return True

    def ripple_delete(self, clip_ids) -> List["TimelineClip"]:
        """Remove clips and close the gap(s) on ALL tracks so narration,
        captions and picture stay in sync. Linked clips occupying the
        same interval close that gap ONCE (union of removed intervals),
        not once per clip."""
        targets = [self.find(cid) for cid in dict.fromkeys(clip_ids)]
        targets = [c for c in targets if c is not None]
        if not targets:
            return []
        intervals = sorted((c.start, c.end) for c in targets)
        merged = []
        for start, end in intervals:
            if merged and start <= merged[-1][1] + 1e-9:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        removed = []
        for clip in targets:
            gone = self.remove(clip.id)
            if gone is not None:
                removed.append(gone)
        for other in self.clips:
            shift = sum(end - start for start, end in merged
                        if end <= other.start + 1e-9)
            if shift:
                other.start = max(0.0, other.start - shift)
        self._sort()
        return removed

    def ripple_trim(self, clip_id: int, start: Optional[float] = None,
                    end: Optional[float] = None) -> bool:
        """Trim a clip and shift everything after it by the same delta,
        keeping all tracks in sync. Returns False if nothing changed."""
        clip = self.find(clip_id)
        if clip is None:
            return False
        old_start, old_end = clip.start, clip.end
        if end is not None:
            clip.trim_end(end)
            delta = clip.end - old_end
            shift = delta
            anchor = old_end
        elif start is not None:
            clip.trim_start(start)
            delta = clip.start - old_start
            # Head ripple: the clip itself moves with the ripple, so its
            # start returns to the anchor and later clips shift by delta.
            clip.start = old_start
            shift = -delta
            anchor = old_end
        else:
            return False
        if abs(delta) < 1e-9:
            return False
        for other in self.clips:
            if other.id != clip.id and other.start >= anchor - 1e-9:
                other.start = max(0.0, other.start + shift)
        self._sort()
        return True

    def close_gap(self, at: float) -> float:
        """Close the empty gap containing `at` on the picture track,
        shifting later clips on all tracks left. Returns gap width."""
        occupied = sorted(
            (c.start, c.end) for c in self.clips if c.track == 0)
        cursor = 0.0
        for start, end in occupied:
            if cursor < at < start:
                width = start - cursor
                for other in self.clips:
                    if other.start >= start - 1e-9:
                        other.start = max(cursor, other.start - width)
                self._sort()
                return width
            cursor = max(cursor, end)
        return 0.0

    def snap_candidates(self, exclude_ids=()) -> List[float]:
        points = [0.0]
        excluded = set(exclude_ids or ())
        for clip in self.clips:
            if clip.id in excluded:
                continue
            points.extend([clip.start, clip.end])
        for marker in self.markers:
            points.append(float(marker.get("time", 0.0)))
        return points

    def _sort(self) -> None:
        self.clips.sort(key=lambda clip: (clip.track, clip.start))

    def to_segments(self):
        """Convert back to the project Segment model."""
        from core.project import Segment, Visual, Audio
        segments = []
        for index, clip in enumerate(
                [clip for clip in self.clips
                 if clip.role not in ("audio", "caption") and clip.track == 0], 1):
            if clip.original_segment is not None:
                segment = copy.deepcopy(clip.original_segment)
                segment.id = index
                segment.visual.file = clip.source_path
                segment.visual.start = clip.in_point
                segment.visual.end = clip.out_point
                segment.audio.file = clip.linked_audio or segment.audio.file
                segment.analysis_data = dict(segment.analysis_data or {})
                segment.analysis_data["effects"] = dict(clip.effects)
                segments.append(segment)
                continue
            segments.append(Segment(
                id=index,
                visual=Visual(
                    type="image" if clip.media_type == "image" else "clip",
                    file=clip.source_path,
                    start=clip.in_point,
                    end=clip.out_point,
                ),
                audio=Audio(file=clip.linked_audio, duration=None),
                analysis_data={"effects": dict(clip.effects)},
            ))
        return segments

    @classmethod
    def from_project(cls, project) -> "Timeline":
        timeline = cls(name=getattr(project, "name", "Untitled"))
        timeline.markers = [
            {"time": float(item.get("time", 0.0)),
             "name": str(item.get("name", "Marker")),
             "color": str(item.get("color", "#ffd166"))}
            for item in (getattr(project, "settings", {}) or {}).get(
                "timeline_markers", [])
        ]
        caption_mode = str(
            (getattr(project, "settings", {}) or {}).get(
                "caption_mode", "burn_in"))
        cursor = 0.0
        for segment in getattr(project, "segments", []):
            visual = segment.visual
            path = visual.file or getattr(segment, "source_path", "") or ""
            in_point = float(visual.start or 0.0)
            end = float(visual.end or 0.0)
            duration = max(0.05, end - in_point) if end > in_point else 3.0
            clip_effects = dict(
                (getattr(segment, "analysis_data", {}) or {}).get(
                    "effects", {}) or {})
            media_type = "image" if visual.type == "image" else "video"
            if (project.settings.get("panel_crop")
                    and len(getattr(project, "segments", ())) <= 200
                    and media_type in ("image", "video")
                    and path and os.path.exists(path)):
                from core.editor.framing import content_box
                box = content_box(path, in_point)
                if box and media_type == "video":
                    # A video crop must cover a substantial, stable area;
                    # otherwise a title band or logo becomes the whole frame.
                    area = box[2] * box[3]
                    if area < 0.35 or box[2] < 0.40 or box[3] < 0.30:
                        box = None
                if box:
                    clip_effects["crop_box"] = list(box)
            timeline.add(TimelineClip(
                source_path=path, start=cursor, duration=duration,
                in_point=in_point, name=f"Scene {segment.id}",
                media_type=media_type, effects=clip_effects,
                linked_audio=segment.audio.file, original_segment=segment,
            ))
            if segment.audio.file and os.path.exists(segment.audio.file):
                audio_duration = float(segment.audio.duration or duration)
                timeline.add(TimelineClip(
                    source_path=segment.audio.file, start=cursor,
                    duration=audio_duration, track=2, media_type="audio",
                    name=f"Narration {segment.id}", linked_audio=segment.audio.file,
                    role="audio"))
            if caption_mode != "off":
                base_safe = caption_mode == "safe_area"
                groups = caption_groups(
                    getattr(segment, "dialogue", []),
                    float(visual.start or 0.0), duration)
                if not groups and (segment.narration or "").strip():
                    # Recap captions must show the narration viewers hear,
                    # not only source dialogue (comic projects have none).
                    words = segment.narration.split()
                    span = float(segment.audio.duration or duration)
                    per = max(1, len(words) // max(1, int(span // 2.5) or 1))
                    groups = []
                    for i in range(0, len(words), per):
                        chunk = words[i:i + per]
                        groups.append((
                            span * i / len(words),
                            span * min(len(words), i + per) / len(words),
                            " ".join(chunk)))
                for d_start_time, d_end_time, text in groups:
                    safe_area = base_safe
                    if (project.settings.get("caption_avoid_source", False)
                            and path and os.path.exists(path)):
                        try:
                            from core.editor.source_text import caption_side
                            source_time = (
                                float(visual.start or 0.0) + d_start_time)
                            safe_area = (
                                safe_area
                                or caption_side(path, source_time) == "top")
                        except Exception:
                            pass
                    d_start = cursor + d_start_time
                    d_end = cursor + max(d_start_time + 0.1, d_end_time)
                    timeline.add(TimelineClip(
                        "", start=d_start, duration=d_end - d_start, track=3,
                        media_type="caption", role="caption", text=text,
                        name="Caption",
                        effects=({"caption_safe_area": True}
                                 if safe_area else {})))
            cursor += duration
        return timeline

    def missing_media(self) -> List[str]:
        return [clip.source_path for clip in self.clips
                if clip.source_path and not os.path.exists(clip.source_path)]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "clips": [clip.to_dict() for clip in self.clips],
            "muted_tracks": sorted(self.muted_tracks),
            "hidden_tracks": sorted(self.hidden_tracks),
            "locked_tracks": sorted(self.locked_tracks),
            "solo_tracks": sorted(self.solo_tracks),
            "track_heights": {str(k): int(v)
                              for k, v in self.track_heights.items()},
            "markers": copy.deepcopy(self.markers),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Timeline":
        timeline = cls(name=data.get("name", "Recovered"))
        timeline.muted_tracks = {int(v) for v in data.get("muted_tracks", [])}
        timeline.hidden_tracks = {int(v) for v in data.get("hidden_tracks", [])}
        timeline.locked_tracks = {int(v) for v in data.get("locked_tracks", [])}
        timeline.solo_tracks = {int(v) for v in data.get("solo_tracks", [])}
        timeline.track_heights = {
            int(k): int(v) for k, v in (data.get("track_heights") or {}).items()}
        timeline.markers = [
            {"time": float(item.get("time", 0.0)),
             "name": str(item.get("name", "Marker")),
             "color": str(item.get("color", "#ffd166"))}
            for item in (data.get("markers") or [])
            if float(item.get("time", 0.0)) >= 0.0]
        timeline.markers.sort(key=lambda item: item["time"])
        for item in data.get("clips", []):
            timeline.add(TimelineClip.from_dict(item))
        return timeline
