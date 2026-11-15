"""Real-media soak harness for the Assemble editor.

Generates synthetic 1080p and 4K footage with FFmpeg, builds a long timeline,
measures model roundtrip, preview extraction and a short export, and writes a
JSON report. No Qt imports.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.editor.model import Timeline, TimelineClip
from core.editor.render import render_timeline
from core.ffmpeg_utils import FFmpegError, probe, run_ffmpeg


def _timed(function, *args, **kwargs):
    started = time.perf_counter()
    result = function(*args, **kwargs)
    return result, time.perf_counter() - started


def generate_clip(path: str, width: int, height: int, seconds: int) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    run_ffmpeg([
        "-f", "lavfi",
        "-i", f"testsrc2=size={width}x{height}:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
        "-t", str(seconds), "-c:v", "libx264", "-preset", "ultrafast",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path,
    ])


def build_timeline(source: str, clip_count: int, clip_seconds: float,
                   width: int, height: int) -> Timeline:
    timeline = Timeline(name="Soak")
    for index in range(clip_count):
        timeline.add(TimelineClip(
            source, start=index * clip_seconds, duration=clip_seconds,
            track=0, media_type="video", role="video"))
    overlay_count = min(100, max(1, clip_count // 10))
    spacing = clip_count * clip_seconds / overlay_count
    for index in range(overlay_count):
        start = index * spacing
        timeline.add(TimelineClip(
            source, start=start, duration=5.0, track=1,
            media_type="video", role="video", opacity=0.5, scale=0.3,
            position_x=18, position_y=18))
        timeline.add(TimelineClip(
            "", start=start + 1.0, duration=4.0, track=3,
            media_type="caption", role="caption", text=f"Week {index}"))
    return timeline


def stream_durations(path: str) -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,duration", "-of", "json", path,
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    durations = {}
    for stream in data.get("streams", []):
        kind = stream.get("codec_type")
        try:
            durations[kind] = float(stream.get("duration", 0) or 0)
        except ValueError:
            durations[kind] = 0.0
    return durations


def stream_start_times(path: str) -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,start_time", "-of", "json", path,
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    starts = {}
    for stream in data.get("streams", []):
        try:
            starts[stream.get("codec_type")] = float(
                stream.get("start_time", 0) or 0)
        except ValueError:
            starts[stream.get("codec_type")] = 0.0
    return starts


def build_corpus_timeline(corpus: str, minutes: int,
                          overlay_image: str) -> Timeline:
    duration = max(0.5, float(probe(corpus).get("duration", 0.5)))
    total = minutes * 60.0
    count = max(1, int(total / duration))
    timeline = Timeline(name="Corpus soak")
    for index in range(count):
        start = index * duration
        timeline.add(TimelineClip(
            corpus, start=start, duration=duration, track=0,
            media_type="video", role="video"))
        timeline.add(TimelineClip(
            corpus, start=start, duration=duration, track=2,
            media_type="video", role="audio"))
    for index in range(max(1, count // 10)):
        start = index * (total / max(1, count // 10))
        timeline.add(TimelineClip(
            overlay_image, start=start, duration=4.0, track=1,
            media_type="image", role="video", opacity=0.7,
            scale=0.3, position_x=24, position_y=24))
        timeline.add(TimelineClip(
            "", start=start + 0.5, duration=4.0, track=3,
            media_type="caption", role="caption",
            text=f"Corpus caption {index + 1}"))
    return timeline


def extract_frames(source: str, output_dir: str, count: int) -> float:
    os.makedirs(output_dir, exist_ok=True)
    duration = max(0.1, float(probe(source).get("duration", 0.1)))
    started = time.perf_counter()
    for index in range(count):
        seconds = duration * (index + 1) / (count + 1)
        run_ffmpeg([
            "-ss", f"{seconds:.3f}", "-i", source,
            "-frames:v", "1", "-q:v", "2", "-y",
            os.path.join(output_dir, f"frame_{index:02d}.jpg"),
        ])
    return time.perf_counter() - started


def _ffmpeg_processes() -> int:
    try:
        import psutil
    except ImportError:
        return -1
    count = 0
    for process in psutil.process_iter(["name"]):
        name = (process.info.get("name") or "").lower()
        if name in ("ffmpeg.exe", "ffmpeg"):
            count += 1
    return count


class MemoryWatch:
    """Sample Python RSS and the FFmpeg child-process tree while rendering."""

    def __init__(self):
        try:
            import psutil
            self.process = psutil.Process(os.getpid())
        except ImportError:
            self.process = None
        self.start_rss = self._rss()
        self.python_peak = self.start_rss
        self.child_peak = 0
        self.tree_peak = self.start_rss
        self.max_children = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._sample, daemon=True)

    def _rss(self) -> int:
        if self.process is None:
            return 0
        try:
            return self.process.memory_info().rss
        except Exception:
            return 0

    def _sample(self):
        while not self._stop.wait(0.25):
            python_rss = self._rss()
            child_rss = 0
            children = []
            if self.process is not None:
                try:
                    children = self.process.children(recursive=True)
                    for child in children:
                        try:
                            child_rss += child.memory_info().rss
                        except Exception:
                            continue
                except Exception:
                    children = []
            self.python_peak = max(self.python_peak, python_rss)
            self.child_peak = max(self.child_peak, child_rss)
            self.tree_peak = max(
                self.tree_peak, python_rss + child_rss)
            self.max_children = max(self.max_children, len(children))

    def start(self):
        self._thread.start()
        return self

    def stop(self) -> dict:
        self._stop.set()
        self._thread.join(timeout=2.0)
        end_rss = self._rss()
        return {
            "start_mb": round(self.start_rss / 1024 / 1024, 1),
            "python_peak_mb": round(self.python_peak / 1024 / 1024, 1),
            "ffmpeg_peak_mb": round(self.child_peak / 1024 / 1024, 1),
            "peak_mb": round(self.tree_peak / 1024 / 1024, 1),
            "end_mb": round(end_rss / 1024 / 1024, 1),
            "growth_mb": round(
                (self.tree_peak - self.start_rss) / 1024 / 1024, 1),
            "max_children": self.max_children,
        }


def _manifest_count(work_dir: str) -> int:
    path = os.path.join(work_dir, "render_manifest.json")
    if not os.path.exists(path):
        return 0
    try:
        with open(path, encoding="utf-8") as handle:
            return len(json.load(handle).get("clips", {}))
    except (OSError, ValueError):
        return 0


def _kill_tree(process) -> None:
    try:
        import psutil
        parent = psutil.Process(process.pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except Exception:
                pass
        parent.kill()
    except Exception:
        process.kill()


def run_resume_test(source: str, tmp: str) -> dict:
    work = os.path.join(tmp, "resume_work")
    output = os.path.join(tmp, "resume_output.mp4")
    worker = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "render_worker.py")
    clip_seconds = min(6.0, float(probe(source).get("duration", 6.0)))
    command = [
        sys.executable, worker, "--source", source,
        "--output", output, "--work", work,
        "--clips", "30", "--duration", str(clip_seconds),
        "--width", "640", "--height", "360",
    ]
    first = subprocess.Popen(
        command, cwd=os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + 60
    while time.time() < deadline:
        if _manifest_count(work) >= 5:
            break
        if first.poll() is not None:
            break
        time.sleep(0.1)
    before = _manifest_count(work)
    _kill_tree(first)
    first.wait(timeout=10)
    time.sleep(1.0)
    after_kill = _manifest_count(work)

    second = subprocess.run(command, cwd=os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), capture_output=True, text=True)
    duration = probe(output).get("duration", 0) if os.path.exists(output) else 0
    final_count = _manifest_count(work)
    return {
        "clips_before_kill": before,
        "clips_after_kill": after_kill,
        "clips_after_resume": final_count,
        "resume_exit": second.returncode,
        "duration": duration,
        "reused": after_kill > 0,
        "passed": (
            before >= 5 and after_kill >= before and final_count == 30
            and second.returncode == 0
            and duration >= 30 * clip_seconds - 2.0),
    }


def run_4k_project(source: str, minutes: int, tmp: str,
                   full_render: bool = False) -> dict:
    clip_seconds = max(0.5, float(probe(source).get("duration", 0.5)))
    count = max(1, int(minutes * 60 / clip_seconds))
    timeline = build_timeline(
        source, count, clip_seconds, 3840, 2160)
    data = timeline.to_dict()
    project_file = os.path.join(tmp, "project_4k.json")
    started = time.perf_counter()
    with open(project_file, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    with open(project_file, encoding="utf-8") as handle:
        restored = Timeline.from_dict(json.load(handle))
    roundtrip = time.perf_counter() - started
    frames = extract_frames(
        source, os.path.join(tmp, "frames_project_4k"), 5)
    expected = minutes * 60.0
    result = {
        "minutes": minutes,
        "clips": len(restored.clips),
        "duration": max(c.end for c in restored.clips),
        "json_bytes": len(json.dumps(data)),
        "roundtrip_seconds": round(roundtrip, 3),
        "preview_seconds": round(frames, 3),
        "passed": (
            roundtrip < 8.0 and frames < 30.0
            and max(c.end for c in restored.clips) >= expected - 2.0),
    }
    if full_render:
        output = os.path.join(tmp, "project_4k_export.mp4")
        _, seconds = _timed(
            render_timeline, restored, output,
            {"width": 3840, "height": 2160, "fps": 30,
             "quality_preset": "Draft", "encoder": "libx264",
             "normalize_loudness": False},
            work_dir=os.path.join(tmp, "project_4k_render"))
        info = probe(output)
        result["export"] = {
            "seconds": round(seconds, 3),
            "duration": info.get("duration", 0.0),
            "size": os.path.getsize(output),
        }
        result["passed"] = (
            result["passed"]
            and info.get("duration", 0.0) >= expected - 2.0
            and seconds < 7200.0)
    return result


def render_cycles(source: str, count: int, tmp: str) -> list:
    timings = []
    for index in range(count):
        timeline = Timeline(name=f"Cycle {index}")
        for offset in range(3):
            timeline.add(TimelineClip(
                source, start=offset * 2.0, duration=2.0, track=0,
                media_type="video", role="video"))
        output = os.path.join(tmp, f"cycle_{index}.mp4")
        _, seconds = _timed(
            render_timeline, timeline, output,
            {"width": 1920, "height": 1080, "fps": 30,
             "quality_preset": "Draft", "encoder": "libx264",
             "normalize_loudness": False},
            work_dir=os.path.join(tmp, f"cycle_work_{index}"))
        timings.append({
            "seconds": round(seconds, 3),
            "duration": probe(output).get("duration", 0),
        })
    return timings


def run(quick: bool, keep: bool, report_path: str,
        long_render: bool = False, cycles: int = 3,
        long_minutes: int = 10, long_height: int = 1080,
        corpus: str = "", corpus_minutes: int = 10,
        resume_test: bool = False, project_4k_minutes: int = 0,
        project_4k_render: bool = False) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError(
            "FFmpeg/ffprobe are not on PATH. Install them or run from a shell "
            "with the bundled binaries on PATH.")
    tmp = tempfile.mkdtemp(prefix="assemble_soak_")
    report = {
        "mode": "quick" if quick else "full",
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "checks": {},
    }
    try:
        hd = os.path.join(tmp, "hd.mp4")
        uhd = os.path.join(tmp, "uhd.mp4")
        generate_clip(hd, 1920, 1080, 5)
        generate_clip(uhd, 3840, 2160, 4)
        report["media"] = {"hd": probe(hd), "uhd": probe(uhd)}

        clip_count = 300 if quick else 1200
        clip_seconds = 3.0 if quick else 3.0
        timeline = build_timeline(hd, clip_count, clip_seconds, 1920, 1080)
        data = timeline.to_dict()
        restored, roundtrip_seconds = _timed(Timeline.from_dict, data)
        project_file = os.path.join(tmp, "soak_timeline.json")
        save_started = time.perf_counter()
        with open(project_file, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        with open(project_file, encoding="utf-8") as handle:
            from_disk = Timeline.from_dict(json.load(handle))
        save_load_seconds = time.perf_counter() - save_started
        report["timeline"] = {
            "clips": len(restored.clips),
            "duration": max(c.end for c in restored.clips),
            "roundtrip_seconds": round(roundtrip_seconds, 3),
            "save_load_seconds": round(save_load_seconds, 3),
            "json_bytes": len(json.dumps(data)),
        }
        report["checks"]["timeline_roundtrip"] = (
            roundtrip_seconds < 8.0
            and save_load_seconds < 8.0
            and len(from_disk.clips) == len(timeline.clips))

        frame_seconds = extract_frames(
            hd, os.path.join(tmp, "frames"), 10 if quick else 25)
        report["preview"] = {
            "frames": 10 if quick else 25,
            "seconds": round(frame_seconds, 3),
        }
        report["checks"]["preview"] = frame_seconds < 30.0
        uhd_frame_seconds = extract_frames(
            uhd, os.path.join(tmp, "frames_4k"), 3)
        report["preview_4k"] = {
            "frames": 3,
            "seconds": round(uhd_frame_seconds, 3),
        }
        report["checks"]["preview_4k"] = uhd_frame_seconds < 30.0

        export_timeline = Timeline(name="Export soak")
        for index in range(3 if quick else 6):
            export_timeline.add(TimelineClip(
                hd, start=index * 2.0, duration=2.0, track=0,
                media_type="video", role="video"))
        output = os.path.join(tmp, "soak_export.mp4")
        work = os.path.join(tmp, "render_work")
        _, export_seconds = _timed(
            render_timeline, export_timeline, output,
            {"width": 1920, "height": 1080, "fps": 30,
             "quality_preset": "Draft", "encoder": "libx264",
             "normalize_loudness": False},
            work_dir=work)
        rendered = probe(output)
        report["export"] = {
            "seconds": round(export_seconds, 3),
            "duration": rendered.get("duration", 0),
            "size": os.path.getsize(output),
        }
        report["checks"]["export"] = (
            export_seconds < 90.0 and rendered.get("duration", 0) > 1.0)

        uhd_timeline = Timeline(name="4K export soak")
        for index in range(2):
            uhd_timeline.add(TimelineClip(
                uhd, start=index * 1.5, duration=1.5, track=0,
                media_type="video", role="video"))
        uhd_output = os.path.join(tmp, "soak_export_4k.mp4")
        _, uhd_export_seconds = _timed(
            render_timeline, uhd_timeline, uhd_output,
            {"width": 3840, "height": 2160, "fps": 30,
             "quality_preset": "Draft", "encoder": "libx264",
             "normalize_loudness": False},
            work_dir=os.path.join(tmp, "render_work_4k"))
        rendered_4k = probe(uhd_output)
        report["export_4k"] = {
            "seconds": round(uhd_export_seconds, 3),
            "duration": rendered_4k.get("duration", 0),
            "size": os.path.getsize(uhd_output),
        }
        report["checks"]["export_4k"] = (
            uhd_export_seconds < 120.0
            and rendered_4k.get("width") == 3840)

        cycle_count = 0 if quick else max(0, cycles)
        if cycle_count:
            report["cycles"] = render_cycles(hd, cycle_count, tmp)
            report["checks"]["cycles"] = all(
                cycle["duration"] > 5.0 for cycle in report["cycles"])

        before_ffmpeg = _ffmpeg_processes()
        cancel_timeline = Timeline(name="Cancel soak")
        for index in range(15):
            cancel_timeline.add(TimelineClip(
                hd, start=index * 2.0, duration=2.0, track=0,
                media_type="video", role="video"))
        cancel_event = threading.Event()
        timer = threading.Timer(0.8, cancel_event.set)
        timer.start()
        cancelled = False
        try:
            render_timeline(
                cancel_timeline, os.path.join(tmp, "cancelled.mp4"),
                {"width": 1920, "height": 1080, "fps": 30,
                 "quality_preset": "Draft", "encoder": "libx264",
                 "normalize_loudness": False},
                work_dir=os.path.join(tmp, "cancel_work"),
                cancel_event=cancel_event)
        except (RuntimeError, FFmpegError):
            cancelled = True
        finally:
            timer.cancel()
        time.sleep(1.0)
        after_ffmpeg = _ffmpeg_processes()
        report["cancel"] = {
            "cancelled": cancelled,
            "ffmpeg_before": before_ffmpeg,
            "ffmpeg_after": after_ffmpeg,
        }
        report["checks"]["cancel"] = (
            cancelled and after_ffmpeg <= before_ffmpeg)

        if long_render and not quick:
            minutes = max(1, int(long_minutes))
            free_gb = shutil.disk_usage(tmp).free / (1024 ** 3)
            report["disk_free_gb_before_long"] = round(free_gb, 2)
            if free_gb < 2.0:
                raise RuntimeError(
                    f"Only {free_gb:.2f} GB free; long render needs at least "
                    "2 GB of temporary space.")
            long_timeline = Timeline(name="Long soak")
            for index in range(minutes * 12):
                long_timeline.add(TimelineClip(
                    hd, start=index * 5.0, duration=5.0, track=0,
                    media_type="video", role="video"))
            long_width = long_height * 16 // 9
            watch = MemoryWatch().start()
            try:
                _, long_seconds = _timed(
                    render_timeline, long_timeline,
                    os.path.join(tmp, "long_export.mp4"),
                    {"width": long_width, "height": long_height, "fps": 30,
                     "quality_preset": "Draft", "encoder": "libx264",
                     "normalize_loudness": False},
                    work_dir=os.path.join(tmp, "long_work"))
            finally:
                memory = watch.stop()
            long_probe = probe(os.path.join(tmp, "long_export.mp4"))
            report["long_export"] = {
                "minutes": minutes,
                "width": long_probe.get("width", 0),
                "height": long_probe.get("height", 0),
                "seconds": round(long_seconds, 3),
                "duration": long_probe.get("duration", 0),
                "memory": memory,
            }
            required = max(2.0, minutes * 60 - 2.0)
            report["checks"]["long_export"] = (
                long_seconds < max(900.0, minutes * 30.0)
                and long_probe.get("duration", 0) >= required
                and memory["growth_mb"] < 2048.0)

        if corpus and not quick:
            if not os.path.exists(corpus):
                raise FileNotFoundError(f"Corpus media not found: {corpus}")
            overlay = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "samples", "audio", "comic_title.png")
            if not os.path.exists(overlay):
                overlay = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "docs", "screenshots", "app_running.png")
            corpus_timeline = build_corpus_timeline(
                corpus, corpus_minutes, overlay)
            watch = MemoryWatch().start()
            try:
                _, corpus_seconds = _timed(
                    render_timeline, corpus_timeline,
                    os.path.join(tmp, "corpus_export.mp4"),
                    {"width": 1920, "height": 1080, "fps": 30,
                     "quality_preset": "Draft", "encoder": "libx264",
                     "normalize_loudness": False},
                    work_dir=os.path.join(tmp, "corpus_work"))
            finally:
                memory = watch.stop()
            output = os.path.join(tmp, "corpus_export.mp4")
            streams = stream_durations(output)
            starts = stream_start_times(output)
            expected = corpus_minutes * 60.0
            report["corpus"] = {
                "source": corpus,
                "minutes": corpus_minutes,
                "clips": len(corpus_timeline.clips),
                "seconds": round(corpus_seconds, 3),
                "video_duration": streams.get("video", 0),
                "audio_duration": streams.get("audio", 0),
                "video_start": starts.get("video", 0),
                "audio_start": starts.get("audio", 0),
                "memory": memory,
            }
            report["checks"]["corpus_render"] = (
                corpus_seconds < max(3600.0, corpus_minutes * 120.0)
                and streams.get("video", 0) >= expected - 2.0)
            report["checks"]["corpus_av_sync"] = (
                streams.get("audio", 0) > 0
                and abs(streams.get("video", 0)
                        - streams.get("audio", 0)) < 0.5
                and abs(starts.get("video", 0)
                        - starts.get("audio", 0)) < 0.1)
            report["checks"]["corpus_memory"] = (
                memory["peak_mb"] < 8192.0)

        if resume_test and not quick:
            result = run_resume_test(corpus or hd, tmp)
            report["resume"] = result
            report["checks"]["resume"] = result["passed"]

        if project_4k_minutes and not quick:
            result = run_4k_project(
                uhd, project_4k_minutes, tmp,
                full_render=project_4k_render)
            report["project_4k"] = result
            report["checks"]["project_4k"] = result["passed"]

        report["passed"] = all(report["checks"].values())
        report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        return report
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            report["workspace"] = tmp
        os.makedirs(os.path.dirname(os.path.abspath(report_path)),
                    exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--long", action="store_true")
    parser.add_argument("--long-minutes", type=int, default=10)
    parser.add_argument("--long-height", type=int, default=1080)
    parser.add_argument("--corpus", default="")
    parser.add_argument("--corpus-minutes", type=int, default=10)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--project-4k-minutes", type=int, default=0)
    parser.add_argument("--project-4k-render", action="store_true")
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument(
        "--report", default="dist/release/soak_report.json")
    args = parser.parse_args()
    report = run(args.quick, args.keep, args.report,
                 long_render=args.long, cycles=args.cycles,
                 long_minutes=args.long_minutes,
                 long_height=args.long_height,
                 corpus=args.corpus,
                 corpus_minutes=args.corpus_minutes,
                 resume_test=args.resume,
                 project_4k_minutes=args.project_4k_minutes,
                 project_4k_render=args.project_4k_render)
    print(json.dumps(report, indent=2))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
