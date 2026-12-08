"""Automatic export QC for agent-produced media.

Checks are deliberately conservative and inspectable: streams, duration,
audio/video sync, resolution, sample rate, channels, and audio levels.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List

from core.ffmpeg_utils import FFmpegError, probe, tool_path


@dataclass
class QcIssue:
    severity: str
    code: str
    message: str


@dataclass
class QcReport:
    path: str
    ok: bool
    duration: float = 0.0
    video: Dict[str, Any] = field(default_factory=dict)
    audio: Dict[str, Any] = field(default_factory=dict)
    issues: List[QcIssue] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path, "ok": self.ok,
            "duration": self.duration, "video": self.video,
            "audio": self.audio, "metrics": self.metrics,
            "issues": [asdict(issue) for issue in self.issues],
        }


def _streams(path: str) -> Dict[str, Any]:
    command = [tool_path("ffprobe"), "-v", "quiet", "-print_format", "json",
               "-show_format", "-show_streams", path]
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=60, check=True)
    return json.loads(result.stdout)


def _audio_levels(path: str) -> Dict[str, float]:
    command = [tool_path("ffmpeg"), "-hide_banner", "-i", path,
               "-af", "volumedetect", "-f", "null", "-"]
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=120)
    metrics: Dict[str, float] = {}
    for line in result.stderr.splitlines():
        if "mean_volume:" in line:
            try:
                metrics["mean_volume_db"] = float(
                    line.split("mean_volume:", 1)[1].split("dB")[0])
            except ValueError:
                pass
        if "max_volume:" in line:
            try:
                metrics["max_volume_db"] = float(
                    line.split("max_volume:", 1)[1].split("dB")[0])
            except ValueError:
                pass
    return metrics


def inspect_export(path: str, expected_duration: float | None = None,
                   expected_width: int | None = None,
                   expected_height: int | None = None,
                   require_audio: bool = True) -> QcReport:
    report = QcReport(path=path, ok=False)
    if not os.path.isfile(path):
        report.issues.append(QcIssue("error", "missing", "Export file is missing."))
        return report
    if os.path.getsize(path) < 1024:
        report.issues.append(QcIssue("error", "tiny", "Export file is under 1 KB."))
    try:
        data = _streams(path)
    except (FFmpegError, OSError, subprocess.SubprocessError, ValueError) as exc:
        report.issues.append(QcIssue(
            "error", "probe", f"ffprobe failed: {exc}"))
        return report

    fmt = data.get("format") or {}
    try:
        report.duration = round(float(fmt.get("duration", 0.0) or 0.0), 3)
    except (TypeError, ValueError):
        report.duration = 0.0
    if report.duration <= 0:
        report.issues.append(QcIssue("error", "duration", "Duration is zero."))

    video = next((stream for stream in data.get("streams", [])
                  if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in data.get("streams", [])
                  if stream.get("codec_type") == "audio"), None)
    if video is None:
        report.issues.append(QcIssue("error", "video", "No video stream."))
    else:
        report.video = {
            "codec": video.get("codec_name"),
            "width": int(video.get("width", 0) or 0),
            "height": int(video.get("height", 0) or 0),
            "fps": video.get("r_frame_rate"),
            "duration": float(video.get("duration", 0) or 0),
        }
        if expected_width and report.video["width"] != int(expected_width):
            report.issues.append(QcIssue(
                "error", "resolution",
                f"Width {report.video['width']} != {expected_width}."))
        if expected_height and report.video["height"] != int(expected_height):
            report.issues.append(QcIssue(
                "error", "resolution",
                f"Height {report.video['height']} != {expected_height}."))
    if audio is None:
        if require_audio:
            report.issues.append(QcIssue("error", "audio", "No audio stream."))
    else:
        report.audio = {
            "codec": audio.get("codec_name"),
            "sample_rate": int(audio.get("sample_rate", 0) or 0),
            "channels": int(audio.get("channels", 0) or 0),
            "duration": float(audio.get("duration", 0) or 0),
        }
        if report.audio["sample_rate"] < 32000:
            report.issues.append(QcIssue(
                "warning", "sample_rate",
                f"Low sample rate {report.audio['sample_rate']} Hz."))
        if report.audio["channels"] < 1:
            report.issues.append(QcIssue(
                "error", "channels", "Audio has no channels."))
        if report.video and report.audio["duration"]:
            drift = abs(report.audio["duration"] - report.video["duration"])
            report.metrics["av_drift_seconds"] = round(drift, 3)
            if drift > 0.75:
                report.issues.append(QcIssue(
                    "error", "av_drift",
                    f"Audio/video drift is {drift:.2f}s."))
        try:
            report.metrics.update(_audio_levels(path))
            mean = report.metrics.get("mean_volume_db")
            peak = report.metrics.get("max_volume_db")
            if mean is not None and mean < -45:
                report.issues.append(QcIssue(
                    "warning", "quiet_audio",
                    f"Mean volume is very low ({mean:.1f} dB)."))
            if peak is not None and peak > -0.1:
                report.issues.append(QcIssue(
                    "warning", "clipping",
                    f"Peak volume is {peak:.1f} dB; possible clipping."))
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            report.issues.append(QcIssue(
                "warning", "levels", f"Could not measure levels: {exc}"))

    if expected_duration is not None and report.duration:
        delta = abs(report.duration - float(expected_duration))
        report.metrics["duration_delta_seconds"] = round(delta, 3)
        if delta > 0.75:
            report.issues.append(QcIssue(
                "error", "duration_mismatch",
                f"Duration {report.duration:.2f}s vs expected "
                f"{expected_duration:.2f}s."))
    report.ok = not any(issue.severity == "error"
                        for issue in report.issues)
    return report


def repair_export(path: str, expected_duration: float | None = None,
                  expected_width: int | None = None,
                  expected_height: int | None = None) -> QcReport:
    """Attempt a bounded remux repair: pad/trim audio to picture duration."""
    first = inspect_export(path, expected_duration, expected_width,
                           expected_height, require_audio=True)
    if first.ok:
        return first
    if not os.path.isfile(path):
        return first
    video_duration = float(first.video.get("duration", 0.0) or 0.0)
    if video_duration <= 0 or not first.audio:
        return first
    temporary = path + ".repair.mp4"
    command = [tool_path("ffmpeg"), "-y", "-i", path,
               "-map", "0:v:0", "-map", "0:a:0",
               "-c:v", "copy", "-af", "apad",
               "-t", f"{video_duration:.3f}", "-c:a", "aac",
               "-b:a", "192k", temporary]
    try:
        subprocess.run(command, capture_output=True, text=True,
                       timeout=180, check=True)
        os.replace(temporary, path)
    except (OSError, subprocess.SubprocessError):
        try:
            if os.path.exists(temporary):
                os.remove(temporary)
        except OSError:
            pass
        return first
    return inspect_export(path, expected_duration, expected_width,
                          expected_height, require_audio=True)


def _main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="QC an exported video.")
    parser.add_argument("file")
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument("--no-audio", action="store_true")
    args = parser.parse_args()
    report = inspect_export(
        args.file, expected_duration=args.duration,
        expected_width=args.width, expected_height=args.height,
        require_audio=not args.no_audio)
    print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(_main())
