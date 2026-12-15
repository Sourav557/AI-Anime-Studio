"""Audit a rendered recap against its source and write a flaw report."""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List

from core.ffmpeg_utils import probe


@dataclass
class Finding:
    check: str
    severity: str
    passed: bool
    detail: str


def _run(args: List[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    return result.stderr


def _gaps(path: str, threshold: float = 5.0):
    text = _run(["ffmpeg", "-i", path, "-af",
                 f"silencedetect=noise=-40dB:d={threshold}",
                 "-f", "null", "-"])
    starts = [float(v) for v in re.findall(r"silence_start: ([0-9.]+)", text)]
    ends = [float(v) for v in re.findall(r"silence_end: ([0-9.]+)", text)]
    return list(zip(starts, ends))


def _black(path: str):
    text = _run(["ffmpeg", "-i", path, "-vf",
                 "blackdetect=d=0.5:pix_th=0.10", "-an", "-f", "null", "-"])
    return re.findall(r"black_start:([0-9.]+) black_end:([0-9.]+)", text)


def _freeze(path: str):
    text = _run(["ffmpeg", "-i", path, "-vf",
                 "freezedetect=n=0.003:d=2", "-an", "-f", "null", "-"])
    return re.findall(r"freeze_start: ([0-9.]+)", text)


def _window_levels(path: str, duration: float):
    import subprocess
    levels = []
    for fraction in (0.05, 0.25, 0.5, 0.75, 0.95):
        start = max(0.0, duration * fraction)
        text = _run(["ffmpeg", "-ss", str(start), "-i", path, "-t", "3",
                     "-af", "volumedetect", "-f", "null", "-"])
        match = re.findall(r"mean_volume: (-?[0-9.]+) dB", text)
        if match:
            levels.append(float(match[-1]))
    return levels


def _loudness(path: str) -> float:
    text = _run(["ffmpeg", "-i", path, "-af", "ebur128=peak=true",
                 "-f", "null", "-"])
    match = re.findall(r"I:\s+(-?[0-9.]+) LUFS", text)
    return float(match[-1]) if match else 0.0


def _frame_similarity(source: str, output: str) -> float:
    import cv2
    import numpy as np
    cap_s = cv2.VideoCapture(source)
    cap_o = cv2.VideoCapture(output)
    scores = []
    for fraction in (0.1, 0.25, 0.4, 0.55, 0.7, 0.85):
        ds = float(probe(source).get("duration", 0.0)) * fraction
        do = float(probe(output).get("duration", 0.0)) * fraction
        cap_s.set(cv2.CAP_PROP_POS_MSEC, ds * 1000)
        cap_o.set(cv2.CAP_PROP_POS_MSEC, do * 1000)
        ok_s, a = cap_s.read()
        ok_o, b = cap_o.read()
        if not ok_s or not ok_o:
            continue
        a = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (160, 90))
        b = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (160, 90))
        scores.append(float(np.corrcoef(a.flatten(), b.flatten())[0, 1]))
    cap_s.release()
    cap_o.release()
    return round(sum(scores) / len(scores), 3) if scores else 0.0


def audit(source: str, output: str) -> dict:
    s = probe(source)
    o = probe(output)
    findings: List[Finding] = []

    def add(name, severity, ok, detail):
        findings.append(Finding(name, severity, bool(ok), detail))

    delta = abs(float(o.get("duration", 0)) - float(s.get("duration", 0)))
    add("duration", "high", delta <= 2.0, f"delta={delta:.2f}s")
    same_size = (int(s.get("width", 0)) == int(o.get("width", 0))
                 and int(s.get("height", 0)) == int(o.get("height", 0)))
    add("resolution", "high", same_size,
        f"{s.get('width')}x{s.get('height')} -> {o.get('width')}x{o.get('height')}")
    add("aspect", "high",
        abs(float(s.get("width", 1)) / max(1, float(s.get("height", 1)))
            - float(o.get("width", 1)) / max(1, float(o.get("height", 1)))) < 0.02,
        "aspect ratio preserved")
    add("fps", "medium",
        abs(float(s.get("fps", 0)) - float(o.get("fps", 0))) < 0.2,
        f"{s.get('fps')} -> {o.get('fps')}")
    add("audio", "high", bool(o.get("has_audio")), "audio stream present")

    gaps = _gaps(output)
    worst = max((end - start for start, end in gaps), default=0.0)
    add("silence_gaps", "high", worst <= 5.0,
        f"gaps={len(gaps)} worst={worst:.2f}s")
    black = _black(output)
    source_black = _black(source)
    add("black_frames", "high", len(black) <= len(source_black),
        f"source={len(source_black)} output={len(black)}")
    freeze = _freeze(output)
    source_freeze = _freeze(source)
    allowed = len(source_freeze) + max(3, int(len(source_freeze) * 0.25))
    add("freezes", "medium", len(freeze) <= allowed,
        f"source={len(source_freeze)} output={len(freeze)} allowed={allowed}")
    loudness = _loudness(output)
    add("loudness", "medium", -20.0 <= loudness <= -10.0,
        f"integrated={loudness} LUFS")
    windows = _window_levels(output, float(o.get("duration", 0.0)))
    spread = (max(windows) - min(windows)) if windows else 0.0
    add("audio_consistency", "high", spread <= 8.0,
        f"levels={windows} spread={spread:.1f}dB")
    similarity = _frame_similarity(source, output)
    add("frame_correspondence", "high", similarity >= 0.55,
        f"mean correlation={similarity}")

    report = {
        "source": source, "output": output,
        "source_meta": s, "output_meta": o,
        "findings": [asdict(item) for item in findings],
        "failed": [item.check for item in findings if not item.passed],
    }
    return report


def write_report(report: dict, path: str) -> None:
    Path(path).write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import sys
    result = audit(sys.argv[1], sys.argv[2])
    write_report(result, sys.argv[3] if len(sys.argv) > 3 else "audit.json")
    print(json.dumps(result["failed"], indent=2))
