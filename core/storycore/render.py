"""StoryCore render defaults: desktop 16:9 unless explicitly overridden."""
from __future__ import annotations

from pathlib import Path

from core.agent.qc import inspect_export
from core.editor.render import render_timeline

DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 720


def render_recap(result, output_path: str, width: int = DEFAULT_WIDTH,
                 height: int = DEFAULT_HEIGHT, draft: bool = True) -> dict:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    settings = {
        "width": width, "height": height, "fps": 25,
        "quality_preset": "Draft" if draft else "High",
        "encoder": "libx264", "video_bitrate": "",
        "audio_codec": "aac", "audio_bitrate": "160k",
        "caption_style": {"font_size": 34, "position": "bottom"},
    }
    render_timeline(result.timeline, str(out), settings,
                    work_dir=str(out.parent / f"work_{width}x{height}"))
    qc = inspect_export(str(out), expected_width=width,
                        expected_height=height)
    return {"path": str(out), "qc": qc.ok, "duration": qc.duration,
            "issues": [issue.code for issue in qc.issues]}
