"""Undoable commands for the native Assemble timeline."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from core.editor.model import Timeline, TimelineClip


class Command:
    label = "Edit"

    def execute(self, timeline: Timeline) -> None:
        raise NotImplementedError

    def undo(self, timeline: Timeline) -> None:
        raise NotImplementedError


@dataclass
class AddClip(Command):
    clip: TimelineClip
    label = "Add clip"

    def execute(self, timeline):
        timeline.add(self.clip)

    def undo(self, timeline):
        timeline.remove(self.clip.id)


@dataclass
class DuplicateClip(Command):
    source_id: int
    start: float
    track: int
    label = "Duplicate clip"
    _created: Optional[TimelineClip] = None

    def execute(self, timeline):
        source = timeline.find(self.source_id)
        if source is None:
            return
        self._created = TimelineClip.from_dict(source.to_dict())
        self._created.start = max(0.0, self.start)
        self._created.track = max(0, self.track)
        timeline.add(self._created)

    def undo(self, timeline):
        if self._created:
            timeline.remove(self._created.id)


@dataclass
class DeleteClip(Command):
    clip_id: int
    label = "Delete clip"
    _removed: Optional[TimelineClip] = None

    def execute(self, timeline):
        self._removed = timeline.remove(self.clip_id)

    def undo(self, timeline):
        if self._removed:
            timeline.add(self._removed)


@dataclass
class SplitClip(Command):
    clip_id: int
    at: float
    label = "Split clip"
    _right: Optional[TimelineClip] = None

    def execute(self, timeline):
        self._right = timeline.split(self.clip_id, self.at)

    def undo(self, timeline):
        if self._right:
            timeline.remove(self._right.id)
        # Restore the left clip's original duration.
        if self._right:
            left = timeline.find(self.clip_id)
            if left:
                left.duration += self._right.duration


@dataclass
class TrimClip(Command):
    clip_id: int
    start: Optional[float] = None
    end: Optional[float] = None
    label = "Trim clip"
    _before: Optional[tuple] = None

    def execute(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip is None:
            return
        self._before = (clip.start, clip.duration, clip.in_point)
        timeline.trim(self.clip_id, start=self.start, end=self.end)

    def undo(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip and self._before:
            clip.start, clip.duration, clip.in_point = self._before


@dataclass
class MoveClip(Command):
    clip_id: int
    start: float
    track: int
    label = "Move clip"
    _before: Optional[tuple] = None

    def execute(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip is None:
            return
        self._before = (clip.start, clip.track)
        timeline.move(self.clip_id, self.start, self.track)

    def undo(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip and self._before:
            clip.start, clip.track = self._before


@dataclass
class RippleDeleteClip(Command):
    clip_id: int
    label = "Ripple delete"
    _removed: Optional[TimelineClip] = None
    _shift: Optional[float] = None

    def execute(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip is None:
            return
        self._shift = clip.duration
        removed_end = clip.end
        self._removed = timeline.remove(self.clip_id)
        for other in timeline.clips:
            if other.track == clip.track and other.start >= removed_end:
                other.start = max(0.0, other.start - self._shift)
        timeline._sort()

    def undo(self, timeline):
        if self._removed:
            timeline.add(self._removed)
            for other in timeline.clips:
                if other.id != self._removed.id and other.start >= self._removed.start:
                    other.start += self._shift or 0.0
            timeline._sort()


@dataclass
class ReplaceTimeline(Command):
    """Coalesced undo for interactive drag/trim operations."""
    before: list
    after: list
    label: str = "Edit timeline"

    def execute(self, timeline):
        timeline.clips = list(self.after)
        timeline._sort()

    def undo(self, timeline):
        timeline.clips = list(self.before)
        timeline._sort()


@dataclass
class ReplaceTimelineState(Command):
    """Undoable replacement of clips plus editor track state."""
    before_clips: list
    after_clips: list
    before_state: dict
    after_state: dict
    label: str = "Edit timeline"

    def _apply(self, timeline, clips, state):
        timeline.clips = list(clips)
        timeline._sort()
        for name, value in state.items():
            setattr(timeline, name, value)

    def execute(self, timeline):
        self._apply(timeline, self.after_clips, self.after_state)

    def undo(self, timeline):
        self._apply(timeline, self.before_clips, self.before_state)


@dataclass
class ProjectSettingsCommand(Command):
    """Undoable snapshot of project settings such as media bins."""

    project: object
    before: dict
    after: dict
    label: str = "Project settings"
    on_change: Optional[Callable] = None

    def execute(self, timeline):
        self.project.settings.clear()
        self.project.settings.update(copy.deepcopy(self.after))
        if self.on_change:
            self.on_change()

    def undo(self, timeline):
        self.project.settings.clear()
        self.project.settings.update(copy.deepcopy(self.before))
        if self.on_change:
            self.on_change()


@dataclass
class SetNarration(Command):
    segment_ids: List[str]
    before: dict
    after: str
    project: object = None
    label = "Set narration"

    def execute(self, timeline):
        self._apply(timeline, self.after, True)

    def undo(self, timeline):
        self._apply(timeline, self.before, False)

    def _apply(self, timeline, values, outdated=False):
        for segment in getattr(self.project, "segments", []) or []:
            key = str(segment.id)
            if key in self.segment_ids:
                segment.narration = (values[key] if isinstance(values, dict)
                                     else values)
                segment.voice_outdated = outdated
        by_id = {str(segment.id): segment
                 for segment in getattr(self.project, "segments", []) or []}
        for clip in timeline.clips:
            segment = getattr(clip, "original_segment", None)
            if segment is None:
                candidate = by_id.get(
                    str(getattr(clip, "name", "")).replace("Scene ", ""))
                if candidate is not None:
                    clip.original_segment = candidate
                    segment = candidate
            if segment is None:
                continue
            key = str(segment.id)
            if key in self.segment_ids:
                segment.narration = (values[key] if isinstance(values, dict)
                                     else values)
                segment.voice_outdated = outdated


@dataclass
class ReplaceVoice(Command):
    project: object
    segment_ids: List[str]
    before_audio: dict
    after_audio: dict
    before_clips: list
    after_clips: list
    label = "Regenerate voice"

    def execute(self, timeline):
        self._apply(timeline, self.after_audio, self.after_clips)

    def undo(self, timeline):
        self._apply(timeline, self.before_audio, self.before_clips)

    def _apply(self, timeline, audio, clips):
        timeline.clips = copy.deepcopy(clips)
        for segment in getattr(self.project, "segments", []) or []:
            key = str(segment.id)
            if key in self.segment_ids and key in audio:
                segment.audio.file = audio[key]["file"]
                segment.audio.duration = audio[key]["duration"]
                segment.voice_outdated = audio[key]["outdated"]


@dataclass
class ApplyPlan(Command):
    plan: object
    project: object
    step_ids: object = None  # None = all steps; [] = user selected none
    label = "Apply agent plan"
    before: dict = field(default_factory=dict)
    before_fx: dict = field(default_factory=dict)
    before_clips: dict = field(default_factory=dict)

    def execute(self, timeline):
        from core.semantic.plan import apply_plan
        self.before = {
            str(segment.id): (segment.narration, segment.voice_outdated)
            for segment in getattr(self.project, "segments", []) or []
        }
        self.before_fx = {
            str(segment.id): copy.deepcopy(
                getattr(segment, "analysis_data", {}) or {})
            for segment in getattr(self.project, "segments", []) or []
        }
        self.before_clips = {
            clip.id: copy.deepcopy(dict(clip.effects))
            for clip in timeline.clips
        }
        if self.step_ids is not None and len(self.step_ids) == 0:
            return  # user unchecked every step: apply nothing
        apply_plan(self.project, self.plan,
                   self.step_ids if self.step_ids else None)
        by_id = {str(segment.id): segment
                 for segment in getattr(self.project, "segments", []) or []}
        for clip in timeline.clips:
            segment = by_id.get(
                str(getattr(clip, "name", "")).replace("Scene ", ""))
            if segment is not None:
                clip.effects = dict(
                    (segment.analysis_data or {}).get("effects", {}))

    def undo(self, timeline):
        segments = {str(segment.id): segment
                    for segment in getattr(self.project, "segments", []) or []}
        for key, values in self.before.items():
            segment = segments.get(str(key))
            if segment is None:
                continue
            segment.narration, segment.voice_outdated = values
        for key, data in self.before_fx.items():
            segment = segments.get(str(key))
            if segment is not None:
                segment.analysis_data = copy.deepcopy(data)
        for clip in timeline.clips:
            if clip.id in self.before_clips:
                clip.effects = copy.deepcopy(self.before_clips[clip.id])


@dataclass
class SetClipEffects(Command):
    clip_id: int
    before: dict
    after: dict
    label = "Apply clip effect"

    def execute(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip is not None:
            clip.effects = dict(self.after)

    def undo(self, timeline):
        clip = timeline.find(self.clip_id)
        if clip is not None:
            clip.effects = dict(self.before)


class UndoStack:
    def __init__(self, limit: int = 100):
        self._undo: List[Command] = []
        self._redo: List[Command] = []
        self.limit = limit

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def do(self, command: Command, timeline: Timeline) -> None:
        command.execute(timeline)
        self._undo.append(command)
        if len(self._undo) > self.limit:
            self._undo.pop(0)
        self._redo.clear()

    def undo(self, timeline: Timeline) -> Optional[str]:
        if not self._undo:
            return None
        command = self._undo.pop()
        command.undo(timeline)
        self._redo.append(command)
        return command.label

    def redo(self, timeline: Timeline) -> Optional[str]:
        if not self._redo:
            return None
        command = self._redo.pop()
        command.execute(timeline)
        self._undo.append(command)
        return command.label

