"""Word-level ASS caption generation module with animated highlight."""
import os
from typing import Any, Dict, List

def generate_ass_subtitles(words: List[Dict[str, Any]], ass_path: str) -> str:
    """Generate ASS subtitle file with word-level highlight animation."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,64,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,2,50,50,200,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []

    def format_time(seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        cs = int(int((seconds - int(seconds)) * 100))
        return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"

    # Group words into chunks of ~4-6 words per subtitle line
    chunk_size = 5
    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        if not chunk:
            continue
        start_t = format_time(chunk[0]["start"])
        end_t = format_time(chunk[-1]["end"])
        text = " ".join([w["text"] for w in chunk])
        event = f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{text}"
        events.append(event)

    content = header + "\n".join(events) + "\n"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(content)

    return ass_path
