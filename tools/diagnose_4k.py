"""Isolate 4K normalization failures with explicit FFmpeg binaries."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def generate_source(ffmpeg: str, path: Path, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg, "-y", "-f", "lavfi",
        "-i", "testsrc2=size=3840x2160:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
        "-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
    ]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.PIPE, text=True)


def run_clip(ffmpeg: str, source: Path, output: Path,
             seconds: float, stderr_path: Path,
             preset: str = "veryfast", threads: int = 0) -> dict:
    if output.exists():
        output.unlink()
    stderr_path.parent.mkdir(parents=True, exist_ok=True)
    filter_graph = (
        "scale=3840:2160:force_original_aspect_ratio=decrease,"
        "pad=3840:2160:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p")
    command = [
        ffmpeg, "-y", "-progress", "pipe:1",
        "-ss", "0", "-t", f"{seconds:.3f}", "-i", str(source),
        "-vf", filter_graph, "-an",
        "-c:v", "libx264", "-preset", preset, "-crf", "28",
        "-pix_fmt", "yuv420p"]
    if threads > 0:
        command += ["-threads", str(threads)]
    command += ["-t", f"{seconds:.3f}",
        "-y", str(output),
    ]
    started = time.perf_counter()
    peak_mb = 0.0
    with open(stderr_path, "wb") as stderr:
        process = subprocess.Popen(
            command, stdout=subprocess.DEVNULL, stderr=stderr)
        try:
            proc = psutil.Process(process.pid)
            while process.poll() is None:
                try:
                    peak_mb = max(
                        peak_mb, proc.memory_info().rss / (1024 * 1024))
                except psutil.Error:
                    pass
                time.sleep(0.05)
        finally:
            code = process.wait()
    return {
        "ffmpeg": ffmpeg,
        "seconds": round(time.perf_counter() - started, 3),
        "exit_code": code,
        "peak_rss_mb": round(peak_mb, 1),
        "output_bytes": output.stat().st_size if output.exists() else 0,
        "stderr": str(stderr_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffmpeg", default="")
    parser.add_argument("--clips", type=int, default=1)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--preset", default="veryfast")
    parser.add_argument("--threads", type=int, default=0)
    parser.add_argument("--seconds", type=float, default=4.0)
    parser.add_argument("--out", default="dist/release/4k_diag")
    parser.add_argument("--regenerate", action="store_true")
    args = parser.parse_args()
    ffmpeg = args.ffmpeg or shutil.which("ffmpeg") or ""
    if not ffmpeg or not os.path.exists(ffmpeg):
        raise SystemExit(f"FFmpeg not found: {ffmpeg}")
    output_dir = (ROOT / args.out).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    source = output_dir / "uhd_source.mp4"
    if args.regenerate or not source.exists():
        print(f"Generating 4K source: {source}")
        generate_source(ffmpeg, source, args.seconds + 1.0)
    def run_one(index):
        print(f"Running 4K clip {index + 1}/{args.clips} with {ffmpeg}")
        return run_clip(
            ffmpeg, source, output_dir / f"clip_{index}.mp4",
            args.seconds, output_dir / f"clip_{index}.stderr.log",
            preset=args.preset, threads=args.threads)

    workers = max(1, min(args.workers, args.clips))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(run_one, range(args.clips)))
    for result in results:
        print(json.dumps(result, indent=2))
    print(json.dumps({"results": results}, indent=2))
    return 0 if all(r["exit_code"] == 0 for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
