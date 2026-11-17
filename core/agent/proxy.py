"""Low-resolution proxy render and frame sampling for the critic."""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from typing import List

from core.editor.render import render_timeline
from core.ffmpeg_utils import run_ffmpeg


@dataclass
class ProxyBundle:
    video: str
    frames: List[str]
    directory: str

    def cleanup(self):
        import shutil
        shutil.rmtree(self.directory, ignore_errors=True)


def render_proxy_and_frames(timeline, width=360, height=640,
                            max_seconds=120.0, samples=5) -> ProxyBundle:
    duration = min(float(timeline.duration), float(max_seconds))
    if duration <= 0:
        raise ValueError("Timeline is empty.")
    sliced = timeline if duration >= timeline.duration else timeline.slice_range(
        0.0, duration)
    directory = tempfile.mkdtemp(prefix="agent_proxy_")
    video = os.path.join(directory, "proxy.mp4")
    render_timeline(sliced, video, {
        "width": int(width),
        "height": int(height),
        "fps": 15,
        "quality_preset": "Draft",
        "encoder": "libx264",
        "video_bitrate": "",
        "audio_codec": "aac",
        "audio_bitrate": "128k",
    })
    frames: List[str] = []
    count = max(2, int(samples))
    for index in range(count):
        at = max(0.0, min(duration - 0.05,
                          duration * (index + 0.5) / count))
        path = os.path.join(directory, f"frame_{index:02d}.jpg")
        run_ffmpeg([
            "-ss", f"{at:.3f}", "-i", video, "-frames:v", "1",
            "-q:v", "3", "-y", path])
        if os.path.exists(path) and os.path.getsize(path) > 100:
            frames.append(path)
    if not frames:
        raise RuntimeError("Proxy render produced no frames.")
    return ProxyBundle(video=video, frames=frames, directory=directory)
