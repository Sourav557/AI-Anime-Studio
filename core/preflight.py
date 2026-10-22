"""Preflight check utility for ffmpeg, ffprobe, encoders, disk space, and API keys."""
import shutil
import os
import subprocess
from typing import Dict, Any

def run_preflight_checks() -> Dict[str, Any]:
    results = {}

    # 1. FFmpeg & FFprobe check
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    results["ffmpeg"] = bool(ffmpeg_path)
    results["ffprobe"] = bool(ffprobe_path)

    # 2. GPU encoder detection (NVENC / VideoToolbox / VAAPI with CPU fallback)
    encoder = "libx264 (CPU)"
    try:
        res = subprocess.run(["ffmpeg", "-encoders"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if "h264_nvenc" in res.stdout:
            encoder = "h264_nvenc (NVIDIA GPU)"
        elif "h264_videotoolbox" in res.stdout:
            encoder = "h264_videotoolbox (Apple GPU)"
        elif "h264_vaapi" in res.stdout:
            encoder = "h264_vaapi (Hardware VAAPI)"
    except Exception:
        pass
    results["video_encoder"] = encoder

    # 3. Disk space check (> 2GB free on current drive)
    try:
        free_bytes = shutil.disk_usage(".").free
        free_gb = free_bytes / (1024 * 1024 * 1024)
        results["disk_space_gb"] = round(free_gb, 2)
        results["disk_ok"] = free_gb >= 2.0
    except Exception:
        results["disk_space_gb"] = 0.0
        results["disk_ok"] = False

    # 4. API keys check (optional/warning)
    results["anthropic_key_set"] = bool(os.environ.get("ANTHROPIC_API_KEY"))
    results["openai_key_set"] = bool(os.environ.get("OPENAI_API_KEY"))

    results["all_passed"] = results["ffmpeg"] and results["ffprobe"] and results["disk_ok"]
    return results
