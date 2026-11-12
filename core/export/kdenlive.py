"""Export the assembled project as a Kdenlive/MLT XML project.

Kdenlive is GPL desktop software. We deliberately hand off a project file and
launch it externally rather than embedding Kdenlive inside this Qt app.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from typing import Optional

from core.project import Project, Segment


def _abs(path: str) -> str:
    return os.path.abspath(path).replace("\\", "/")


def _seconds(value: float) -> str:
    value = max(0.0, float(value))
    hours = int(value // 3600)
    minutes = int((value % 3600) // 60)
    seconds = value % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:06.3f}"


def _segment_duration(segment: Segment) -> float:
    start = float(segment.visual.start or 0.0)
    end = float(segment.visual.end or 0.0)
    if end > start:
        return end - start
    if segment.audio.duration:
        return float(segment.audio.duration)
    return 3.0


def write_kdenlive_project(project: Project, output_path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
    width = int(project.settings.get("width", 1080))
    height = int(project.settings.get("height", 1920))
    fps = int(project.settings.get("fps", 30) or 30)

    mlt = ET.Element("mlt", {
        "LC_NUMERIC": "C",
        "version": "7.0.0",
        "title": project.name or "Anime AI Studio",
        "producer": "tractor0",
    })
    ET.SubElement(mlt, "profile", {
        "description": f"{width}x{height} {fps} fps",
        "width": str(width),
        "height": str(height),
        "progressive": "1",
        "sample_aspect_num": "1",
        "sample_aspect_den": "1",
        "display_aspect_num": str(width),
        "display_aspect_den": str(height),
        "frame_rate_num": str(fps),
        "frame_rate_den": "1",
        "colorspace": "709",
    })

    video_playlist = ET.SubElement(mlt, "playlist", {"id": "playlist_video"})
    audio_playlist = ET.SubElement(mlt, "playlist", {"id": "playlist_audio"})
    video_index = 0
    audio_index = 0

    for segment in project.segments:
        duration = _segment_duration(segment)
        visual_file = segment.visual.file or segment.source_path
        if visual_file and os.path.exists(visual_file):
            producer_id = f"video_{video_index}"
            producer = ET.SubElement(mlt, "producer", {
                "id": producer_id,
                "in": "00:00:00.000",
                "out": _seconds(duration),
            })
            ET.SubElement(producer, "property", {"name": "resource"}).text = _abs(visual_file)
            ET.SubElement(producer, "property", {"name": "mlt_service"}).text = (
                "qimage" if segment.visual.type == "image" else "avformat")
            ET.SubElement(producer, "property", {"name": "length"}).text = str(int(duration * fps))
            ET.SubElement(producer, "property", {"name": "kdenlive:clipname"}).text = (
                f"Scene {segment.id}")
            ET.SubElement(video_playlist, "entry", {
                "producer": producer_id,
                "in": "00:00:00.000",
                "out": _seconds(duration),
            })
            video_index += 1

        if segment.audio.file and os.path.exists(segment.audio.file):
            producer_id = f"audio_{audio_index}"
            producer = ET.SubElement(mlt, "producer", {
                "id": producer_id,
                "in": "00:00:00.000",
                "out": _seconds(duration),
            })
            ET.SubElement(producer, "property", {"name": "resource"}).text = _abs(
                segment.audio.file)
            ET.SubElement(producer, "property", {"name": "mlt_service"}).text = "avformat"
            ET.SubElement(producer, "property", {"name": "kdenlive:clipname"}).text = (
                f"Narration {segment.id}")
            ET.SubElement(audio_playlist, "entry", {
                "producer": producer_id,
                "in": "00:00:00.000",
                "out": _seconds(duration),
            })
            audio_index += 1

    tractor = ET.SubElement(mlt, "tractor", {"id": "tractor0"})
    ET.SubElement(tractor, "property", {"name": "kdenlive:projectTractor"}).text = "1"
    ET.SubElement(tractor, "track", {"producer": "playlist_video"})
    ET.SubElement(tractor, "track", {"producer": "playlist_audio"})

    tree = ET.ElementTree(mlt)
    ET.indent(tree, space="  ")
    tree.write(output_path, encoding="utf-8", xml_declaration=True)
    return output_path


def find_kdenlive() -> Optional[str]:
    candidates = [
        os.environ.get("KDENLIVE_PATH", ""),
        r"C:\Program Files\Kdenlive\bin\kdenlive.exe",
        r"C:\Program Files\Kdenlive\kdenlive.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                     "Kdenlive", "bin", "kdenlive.exe"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    executable = shutil_which("kdenlive")
    return executable


def shutil_which(name: str) -> Optional[str]:
    import shutil
    return shutil.which(name)
