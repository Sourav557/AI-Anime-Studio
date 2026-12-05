"""Reference timeline engine semantics.

This module is the executable specification for the native engine. The C++ core must
pass the same behavioral tests before it replaces the editor timeline.
"""

from core.engine_v2.timeline import (
    ClipSpec,
    CommandStack,
    TimelineSpec,
    move_clip,
    split_clip,
    trim_clip,
)

__all__ = [
    "ClipSpec", "TimelineSpec", "CommandStack", "trim_clip", "move_clip",
    "split_clip",
]
