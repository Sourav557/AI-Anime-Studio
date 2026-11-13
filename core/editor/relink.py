"""Relink missing media by filename inside a chosen folder."""
from __future__ import annotations

import os
from typing import Dict, List


def missing_files(timeline) -> List[str]:
    found = []
    seen = set()
    for clip in timeline.clips:
        for path in [clip.source_path, clip.linked_audio, *clip.angles]:
            if not path or path in seen:
                continue
            seen.add(path)
            if not os.path.exists(path):
                found.append(path)
    return found


def build_mapping(missing: List[str], folder: str) -> Dict[str, str]:
    """Map missing paths to files with the same basename under folder."""
    wanted = {os.path.basename(path).lower(): path for path in missing}
    mapping: Dict[str, str] = {}
    if not os.path.isdir(folder):
        return mapping
    for root, _dirs, files in os.walk(folder):
        for name in files:
            key = name.lower()
            if key in wanted and wanted[key] not in mapping:
                mapping[wanted[key]] = os.path.join(root, name)
    return mapping


def apply_mapping(timeline, mapping: Dict[str, str]) -> int:
    """Update clips, linked audio and multicam angles in place."""
    changed = 0
    for clip in timeline.clips:
        if clip.source_path in mapping:
            clip.source_path = mapping[clip.source_path]
            changed += 1
        if clip.linked_audio in mapping:
            clip.linked_audio = mapping[clip.linked_audio]
            changed += 1
        clip.angles = [mapping.get(path, path) for path in clip.angles]
    return changed
