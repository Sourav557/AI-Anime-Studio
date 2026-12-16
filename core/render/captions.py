"""Word-level ASS caption generation module with animated highlight."""
import os
import re
from typing import Any, Dict, List


def caption_chunks(text: str, max_chars: int = 42,
                   max_words: int = 8) -> List[str]:
    """Split narration into full caption lines, never broken word chunks.

    Lines break at sentence/clause boundaries first, then greedily fill up
    to ``max_chars``/``max_words``. A tiny trailing fragment (under 3
    words) is merged into the previous line instead of flashing alone.
    """
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []
    # Clause pieces keep their punctuation: "eyes set on the sky, ready"
    pieces = [p.strip() for p in re.split(r"(?<=[.!?,;:])\s+", cleaned)
              if p.strip()]
    lines: List[str] = []
    current = ""
    for piece in pieces:
        # A single clause longer than a line is split by words.
        while len(piece) > max_chars or len(piece.split()) > max_words:
            words = piece.split()
            take = 0
            length = 0
            for word in words:
                if take >= max_words or (take and length + 1 + len(word)
                                         > max_chars):
                    break
                length += (1 if take else 0) + len(word)
                take += 1
            take = max(take, 1)
            head, piece = " ".join(words[:take]), " ".join(words[take:])
            if current:
                lines.append(current)
                current = ""
            lines.append(head)
        if not piece:
            continue
        candidate = f"{current} {piece}".strip()
        if current and (len(candidate) > max_chars
                        or len(candidate.split()) > max_words):
            lines.append(current)
            current = piece
        else:
            current = candidate
    if current:
        if lines and len(current.split()) < 3:
            lines[-1] = f"{lines[-1]} {current}"
        else:
            lines.append(current)
    return lines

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
        cs = int(round((seconds - int(seconds)) * 100)) % 100
        return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"

    # Group words into chunks of ~4-6 words per subtitle line
    chunk_size = 5
    for i in range(0, len(words), chunk_size):
        chunk = words[i:i + chunk_size]
        if not chunk:
            continue
        start_t = format_time(chunk[0]["start"])
        end_t = format_time(chunk[-1]["end"])
        text = " ".join([w["text"] for w in chunk]).replace("{", "(").replace("}", ")").replace("\n", " ")
        event = f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{text}"
        events.append(event)

    content = header + "\n".join(events) + "\n"
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(content)

    return ass_path


def generate_comic_captions(
    narration: str,
    duration: float,
    ass_path: str,
    width: int,
    height: int,
) -> str:
    """Generate readable comic captions timed evenly across the narration audio."""
    words = (narration or "").split()
    if not words or duration <= 0:
        return ""
    font_size = max(32, int(height * 0.032))
    margin_v = max(90, int(height * 0.12))
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,3,2,2,80,80,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def stamp(seconds: float) -> str:
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        cs = int((seconds - int(seconds)) * 100)
        return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"

    # Full lines/phrases (was 3-word chunks: "A character's glowing"),
    # timed proportionally to each line's word count.
    lines = caption_chunks(narration)
    total = len(words)
    events = []
    seen = 0
    for line in lines:
        count = len(line.split())
        start = duration * seen / total
        end = duration * min(total, seen + count) / total
        seen += count
        text = line.replace("{", "(").replace("}", ")")
        events.append(
            f"Dialogue: 0,{stamp(start)},{stamp(end)},Caption,,0,0,0,,{text}")
    with open(ass_path, "w", encoding="utf-8") as handle:
        handle.write(header + "\n".join(events) + "\n")
    return ass_path
