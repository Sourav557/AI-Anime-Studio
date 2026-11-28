"""FFmpeg utility wrapper using subprocess and argument lists."""
import json
import logging
import os
import subprocess
import sys
import threading
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

# GUI builds must never flash a console window for FFmpeg/FFprobe.
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_SUBPROCESS_FLAGS = ({"creationflags": _NO_WINDOW}
                     if os.name == "nt" else {})


def tool_path(name: str) -> str:
    """Resolve bundled FFmpeg/FFprobe when running from a frozen app."""
    candidates = []
    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
        candidates.extend([
            os.path.join(base, "_internal", "ffmpeg", name + ".exe"),
            os.path.join(base, "ffmpeg", name + ".exe"),
            os.path.join(base, name + ".exe"),
        ])
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "ffmpeg", name + ".exe"))
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return name

class FFmpegError(Exception):
    """Raised when FFmpeg or FFprobe fails."""
    def __init__(self, message: str, stderr: str = ""):
        super().__init__(message)
        self.stderr = stderr

def probe(path: str) -> Dict[str, Any]:
    """Probe media file using ffprobe and return duration, width, height, fps, has_audio."""
    cmd = [
        tool_path("ffprobe"),
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        path
    ]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
            **_SUBPROCESS_FLAGS
        )
    except subprocess.CalledProcessError as e:
        raise FFmpegError(f"ffprobe failed for {path}", e.stderr)
    except FileNotFoundError:
        raise FFmpegError("ffprobe executable not found in PATH.")

    data = json.loads(result.stdout)

    duration = 0.0
    if "format" in data and "duration" in data["format"]:
        try:
            duration = float(data["format"]["duration"])
        except ValueError:
            duration = 0.0

    width = 0
    height = 0
    fps = 0.0
    has_audio = False

    for stream in data.get("streams", []):
        codec_type = stream.get("codec_type")
        if codec_type == "video":
            width = stream.get("width", 0)
            height = stream.get("height", 0)
            r_frame_rate = stream.get("r_frame_rate", "0/1")
            try:
                num, den = map(int, r_frame_rate.split("/"))
                fps = float(num) / float(den) if den > 0 else 0.0
            except (ValueError, ZeroDivisionError):
                fps = 0.0
            if duration == 0.0 and "duration" in stream:
                try:
                    duration = float(stream["duration"])
                except ValueError:
                    pass
        elif codec_type == "audio":
            has_audio = True

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": fps,
        "has_audio": has_audio
    }

def run_ffmpeg(
    args: List[str],
    on_progress: Optional[Callable[[float], None]] = None,
    cancel_event: Optional[threading.Event] = None
) -> None:
    """Run ffmpeg with argument lists, progress parsing, and cancellation support."""
    full_cmd = [tool_path("ffmpeg"), "-y", "-progress", "pipe:1"] + args
    logger.info(f"Running ffmpeg: {' '.join(full_cmd)}")

    try:
        process = subprocess.Popen(
            full_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_SUBPROCESS_FLAGS
        )
    except FileNotFoundError:
        raise FFmpegError("ffmpeg executable not found in PATH.")

    total_duration = 0.0
    # Try to extract total duration from args if present (e.g., -t or input duration)
    # Alternatively, progress outputs 'out_time_ms' or 'out_time'

    stderr_chunks = []

    def read_stderr(err_pipe):
        for line in err_pipe:
            stderr_chunks.append(line)

    stderr_thread = threading.Thread(target=read_stderr, args=(process.stderr,))
    stderr_thread.start()

    try:
        if process.stdout:
            for line in process.stdout:
                if cancel_event and cancel_event.is_set():
                    process.terminate()
                    process.wait()
                    raise FFmpegError("FFmpeg process cancelled by user.")

                line = line.strip()
                if "=" in line:
                    key, val = line.split("=", 1)
                    if key == "out_time_ms":
                        try:
                            time_sec = float(val) / 1000000.0
                            if on_progress and total_duration > 0:
                                progress = min(100.0, (time_sec / total_duration) * 100.0)
                                on_progress(progress)
                        except ValueError:
                            pass
                    elif key == "progress" and val == "end":
                        if on_progress:
                            on_progress(100.0)
    except Exception as e:
        process.terminate()
        process.wait()
        stderr_thread.join()
        if isinstance(e, FFmpegError):
            raise
        raise FFmpegError(f"Error during ffmpeg execution: {e}")

    process.wait()
    stderr_thread.join()

    if process.returncode != 0:
        raise FFmpegError(
            f"FFmpeg failed with exit code {process.returncode}",
            "".join(stderr_chunks))

