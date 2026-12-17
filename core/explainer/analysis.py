"""Episode analysis for the explainer engine.

Probe + adaptive shot detection + keyframes (dedupe) + motion/face/subtitle
signals + audio energy/silence map + faster-whisper dialogue evidence.
Results are cached by content hash so re-runs resume instead of re-decoding.

Reuses: core.ffmpeg_utils.probe/tool_path, core.transcribe.transcribe_video,
core.storycore.ingest._hash_file. The OpenCV shot detector in
core.perception.shots uses a fixed threshold; here the threshold adapts to
the local frame-difference distribution (rolling median + MAD), which keeps
slow pans from splitting and quiet cuts from being missed.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from core.ffmpeg_utils import tool_path
from core.paths import data_dir

ANALYSIS_VERSION = 5
Progress = Optional[Callable[[str, float, str], None]]


class ExplainerError(RuntimeError):
    """User-facing failure (corrupt file, no video stream, cancelled...)."""


def _report(progress: Progress, stage: str, frac: float, msg: str) -> None:
    if progress:
        progress(stage, max(0.0, min(1.0, frac)), msg)


def check_cancel(cancel: Optional[threading.Event]) -> None:
    if cancel is not None and cancel.is_set():
        raise ExplainerError("Cancelled by user.")


# --------------------------------------------------------------------- probe
def probe_media(path: str) -> Dict[str, Any]:
    """Full ffprobe: duration/res/fps/codecs/audio/subtitle streams."""
    cmd = [tool_path("ffprobe"), "-v", "quiet", "-print_format", "json",
           "-show_format", "-show_streams", path]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ExplainerError(f"Could not probe {path}: {exc}") from exc
    if result.returncode != 0:
        raise ExplainerError(
            f"Not a readable media file: {path} "
            f"({result.stderr.strip()[:200]})")
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ExplainerError(f"Corrupt media file: {path}") from exc
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]
    if video is None:
        raise ExplainerError(f"No video stream in {path}.")
    duration = 0.0
    for source in (data.get("format", {}), video):
        try:
            duration = float(source.get("duration") or 0.0)
        except (TypeError, ValueError):
            duration = 0.0
        if duration > 0:
            break
    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = str(video.get(key) or "0/1")
        try:
            num, den = raw.split("/")
            fps = float(num) / float(den) if float(den) else 0.0
        except (ValueError, ZeroDivisionError):
            fps = 0.0
        if fps > 0:
            break
    return {
        "duration": duration,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": fps,
        "video_codec": video.get("codec_name", ""),
        "has_audio": audio is not None,
        "audio_codec": (audio or {}).get("codec_name", ""),
        "subtitle_streams": len(subs),
        "subtitle_languages": [
            (s.get("tags") or {}).get("language", "") for s in subs],
    }


# ------------------------------------------------------- adaptive shot cuts
def boundaries_from_diffs(times: Sequence[float], diffs: Sequence[float],
                          duration: float, min_shot: float = 0.8,
                          floor: float = 14.0, k: float = 6.0,
                          window: int = 41) -> List[float]:
    """Adaptive cut detection over per-sample frame differences (0-255).

    A cut must beat both an absolute floor and the local rolling
    median + k*MAD, so a high-motion action scene does not shatter into
    one shot per punch while a quiet dialogue cut still registers.
    Pure function: unit-tested on synthetic diff series.
    """
    cuts: List[float] = []
    n = len(diffs)
    # Hard sub-cut: a diff far above the global median is a real cut
    # even inside high-motion anime, where the local MAD threshold
    # grows so large that 50+ diffs (feet -> city, planes -> close-up)
    # were swallowed into 38s pseudo-shots and narration drifted.
    ordered = sorted(diffs)
    global_median = ordered[len(ordered) // 2] if ordered else 0.0
    hard = max(42.0, 4.0 * global_median)
    for i in range(n):
        t = float(times[i])
        if t < min_shot or duration - t < 0.4:
            continue
        if cuts and t - cuts[-1] < min_shot:
            continue
        lo, hi = max(0, i - window // 2), min(n, i + window // 2)
        local = sorted(diffs[lo:hi])
        median = local[len(local) // 2] if local else 0.0
        deviations = sorted(abs(v - median) for v in local)
        mad = deviations[len(deviations) // 2] if deviations else 0.0
        threshold = max(floor, median + k * max(mad, 1.5))
        if diffs[i] >= hard:
            threshold = min(threshold, hard)
        if diffs[i] >= threshold:
            # Local maximum within +-1 sample avoids double-counting a
            # fade/dissolve spread over two samples.
            neighbours = [diffs[j] for j in (i - 1, i + 1) if 0 <= j < n]
            if neighbours and diffs[i] < max(neighbours):
                continue
            cuts.append(t)
    return cuts


def dhash(gray_small) -> int:
    """64-bit difference hash of a grayscale array (resized to 9x8)."""
    import cv2
    import numpy as np
    resized = cv2.resize(gray_small, (9, 8))
    bits = (resized[:, 1:] > resized[:, :-1]).flatten()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bool(bit))
    return value


def hamming(a: int, b: int) -> int:
    return bin(int(a) ^ int(b)).count("1")


def dedupe_keyframes(hashes: Sequence[int], max_distance: int = 6
                     ) -> List[bool]:
    """Keep flags: a keyframe is a near-duplicate of the last kept one."""
    keep: List[bool] = []
    last_kept: Optional[int] = None
    for value in hashes:
        if last_kept is not None and hamming(value, last_kept) <= max_distance:
            keep.append(False)
        else:
            keep.append(True)
            last_kept = value
    return keep


# ------------------------------------------------------------------- audio
def audio_energy_map(path: str, has_audio: bool,
                     bucket: float = 0.5) -> Dict[str, Any]:
    """RMS energy per bucket + silence segments, decoded via ffmpeg pipe."""
    empty = {"bucket": bucket, "rms_db": [], "silences": [],
             "mean_db": None, "max_db": None}
    if not has_audio:
        return empty
    cmd = [tool_path("ffmpeg"), "-v", "quiet", "-i", path, "-vn",
           "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=1800)
    except (OSError, subprocess.TimeoutExpired):
        return empty
    if result.returncode != 0 or not result.stdout:
        return empty
    import numpy as np
    samples = np.frombuffer(result.stdout, dtype=np.int16).astype(np.float32)
    per = max(1, int(16000 * bucket))
    rms_db: List[float] = []
    for start in range(0, len(samples), per):
        chunk = samples[start:start + per]
        if chunk.size == 0:
            continue
        rms = float(np.sqrt(np.mean(chunk ** 2))) / 32768.0
        rms_db.append(round(20.0 * math.log10(max(rms, 1e-6)), 2))
    silences: List[Dict[str, float]] = []
    run_start: Optional[int] = None
    for i, db in enumerate(rms_db + [0.0]):
        silent = db < -45.0
        if silent and run_start is None:
            run_start = i
        elif not silent and run_start is not None:
            if (i - run_start) * bucket >= 0.8:
                silences.append({"start": round(run_start * bucket, 2),
                                 "end": round(i * bucket, 2)})
            run_start = None
    return {"bucket": bucket, "rms_db": rms_db, "silences": silences,
            "mean_db": round(sum(rms_db) / len(rms_db), 2) if rms_db else None,
            "max_db": max(rms_db) if rms_db else None}


def energy_at(audio_map: Dict[str, Any], start: float, end: float) -> float:
    """Mean RMS dB over [start,end), mapped to 0..1 (-60..-10 dB)."""
    values = audio_map.get("rms_db") or []
    if not values:
        return 0.0
    bucket = float(audio_map.get("bucket") or 0.5)
    lo = max(0, int(start / bucket))
    hi = min(len(values), max(lo + 1, int(math.ceil(end / bucket))))
    mean_db = sum(values[lo:hi]) / max(1, hi - lo)
    return max(0.0, min(1.0, (mean_db + 60.0) / 50.0))


# -------------------------------------------------------------- transcription
def group_words(words: Sequence[Dict[str, Any]], gap: float = 0.8,
                max_words: int = 18) -> List[Dict[str, Any]]:
    """Group faster-whisper word timestamps into dialogue segments."""
    segments: List[Dict[str, Any]] = []
    current: List[Dict[str, Any]] = []
    for word in words:
        text = str(word.get("text", "")).strip()
        if not text:
            continue
        if current and (float(word["start"]) - float(current[-1]["end"]) > gap
                        or len(current) >= max_words):
            segments.append(_segment_from_words(current))
            current = []
        current.append(word)
    if current:
        segments.append(_segment_from_words(current))
    return segments


def _segment_from_words(words: List[Dict[str, Any]]) -> Dict[str, Any]:
    text = " ".join(str(w["text"]).strip() for w in words)
    text = text.replace(" ,", ",").replace(" .", ".").replace(" !", "!") \
               .replace(" ?", "?").replace(" '", "'")
    return {"start": round(float(words[0]["start"]), 3),
            "end": round(float(words[-1]["end"]), 3), "text": text}


def transcribe_dialogue(path: str, model_size: str = "tiny",
                        language: Optional[str] = None
                        ) -> Tuple[List[Dict[str, Any]], str]:
    """Dialogue evidence via core.transcribe; failure is reported, not fatal.

    A silent or music-only episode still gets a visual explainer; the
    script stage then grounds narration in vision evidence only.
    """
    # The Xet download path stalls on some networks/proxies while plain
    # HTTPS works; bound the download so a first run cannot hang forever.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "180")
    try:
        from core.transcribe import transcribe_video
        words = transcribe_video(path, model_size=model_size,
                                 language=language, beam_size=1,
                                 vad_filter=True)
        return group_words(words), ""
    except Exception as exc:  # model download, decode, no audio...
        return [], f"transcription unavailable: {exc}"


# -------------------------------------------------------------------- shots
@dataclass
class Analysis:
    source: str
    content_hash: str
    probe: Dict[str, Any]
    shots: List[Dict[str, Any]] = field(default_factory=list)
    dialogue: List[Dict[str, Any]] = field(default_factory=list)
    audio_map: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    cache_path: str = ""
    from_cache: bool = False

    @property
    def duration(self) -> float:
        return float(self.probe.get("duration") or 0.0)

    def to_dict(self) -> Dict[str, Any]:
        return {"version": ANALYSIS_VERSION, "source": self.source,
                "content_hash": self.content_hash, "probe": self.probe,
                "shots": self.shots, "dialogue": self.dialogue,
                "audio_map": self.audio_map, "warnings": self.warnings}

    @classmethod
    def from_dict(cls, data: Dict[str, Any], cache_path: str = "",
                  from_cache: bool = False) -> "Analysis":
        return cls(source=data["source"],
                   content_hash=data["content_hash"], probe=data["probe"],
                   shots=data.get("shots", []),
                   dialogue=data.get("dialogue", []),
                   audio_map=data.get("audio_map", {}),
                   warnings=data.get("warnings", []),
                   cache_path=cache_path, from_cache=from_cache)


def _sample_frames(path: str, duration: float, sample_fps: float,
                   progress: Progress,
                   cancel: Optional[threading.Event]
                   ) -> List[Dict[str, Any]]:
    """One sequential decode pass collecting per-sample visual signals."""
    import cv2
    import numpy as np
    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        raise ExplainerError(f"Could not decode video: {path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0) or 25.0
    step = max(1, int(round(fps / sample_fps)))
    face_cascade = None
    cascade_path = os.path.join(
        cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
    if os.path.exists(cascade_path):
        face_cascade = cv2.CascadeClassifier(cascade_path)
    samples: List[Dict[str, Any]] = []
    previous = None
    index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if index % step == 0:
                check_cancel(cancel)
                t = index / fps
                small = cv2.resize(frame, (96, 54))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                # Colour diff, not grayscale: isoluminant cuts (red ->
                # green at equal luma) are invisible in gray but are
                # real shot changes in anime.
                if previous is not None:
                    # Frame diff + histogram distance: a cut to a
                    # similar-brightness scene (sky -> sky) has low
                    # pixel diff but a different colour histogram.
                    pixel = float(np.mean(cv2.absdiff(small, previous)))
                    hist_now = cv2.calcHist([small], [0, 1, 2], None,
                                            [8, 8, 8],
                                            [0, 256, 0, 256, 0, 256])
                    hist_prev = cv2.calcHist([previous], [0, 1, 2],
                                             None, [8, 8, 8],
                                             [0, 256, 0, 256, 0, 256])
                    cv2.normalize(hist_now, hist_now)
                    cv2.normalize(hist_prev, hist_prev)
                    hist_dist = float(cv2.compareHist(
                        hist_now, hist_prev, cv2.HISTCMP_BHATTACHARYYA))
                    diff = pixel + 55.0 * hist_dist
                else:
                    diff = 0.0
                # Burned-in subtitle heuristic: dense horizontal edges in
                # the bottom band that are not present in the middle band.
                edges = cv2.Canny(gray, 60, 160)
                bottom = float(np.mean(edges[int(54 * 0.78):] > 0))
                middle = float(np.mean(edges[int(54 * 0.4):int(54 * 0.6)] > 0))
                subtitle = max(0.0, bottom - middle)
                # Saliency centroid (edge columns) for smart vertical crop.
                col_energy = np.mean(edges > 0, axis=0)
                total = float(col_energy.sum())
                centroid = (float(np.dot(col_energy,
                                         np.arange(96)) / total) / 96.0
                            if total > 0 else 0.5)
                faces = 0
                if face_cascade is not None and len(samples) % 4 == 0:
                    mid = cv2.resize(frame, (320, int(320 * frame.shape[0]
                                                       / max(1, frame.shape[1]))))
                    found = face_cascade.detectMultiScale(
                        cv2.cvtColor(mid, cv2.COLOR_BGR2GRAY),
                        scaleFactor=1.15, minNeighbors=5, minSize=(24, 24))
                    faces = int(len(found)) if found is not None else 0
                samples.append({
                    "t": round(t, 3), "diff": round(diff, 3),
                    "brightness": round(float(gray.mean()) / 255.0, 3),
                    "sharpness": round(min(1.0, float(
                        cv2.Laplacian(gray, cv2.CV_64F).var()) / 900.0), 3),
                    "subtitle": round(subtitle, 4),
                    "crop_center_x": round(max(0.15, min(0.85, centroid)), 3),
                    "faces": faces,
                    "hash": dhash(gray),
                })
                previous = small
                if duration > 0 and len(samples) % 40 == 0:
                    _report(progress, "analyze", 0.05 + 0.45 * t / duration,
                            f"Scanning frames {t:.0f}s / {duration:.0f}s")
            index += 1
    finally:
        capture.release()
    return samples


def _extract_keyframe(path: str, t: float, out_path: Path) -> bool:
    import cv2
    capture = cv2.VideoCapture(path)
    try:
        capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, t) * 1000.0)
        ok, frame = capture.read()
        if not ok:
            return False
        width = 640
        if frame.shape[1] > width:
            height = int(frame.shape[0] * width / frame.shape[1])
            frame = cv2.resize(frame, (width, height))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return bool(cv2.imwrite(str(out_path), frame,
                                [cv2.IMWRITE_JPEG_QUALITY, 85]))
    finally:
        capture.release()


def analyze_video(path: str, cache_dir: Optional[str] = None,
                  transcribe: bool = True, whisper_model: str = "tiny",
                  language: Optional[str] = None, use_cache: bool = True,
                  sample_fps: float = 4.0, progress: Progress = None,
                  cancel: Optional[threading.Event] = None) -> Analysis:
    """Full analysis with content-hash cache (checkpoint/resume)."""
    source = Path(path)
    if not source.is_file():
        raise ExplainerError(f"Video file not found: {path}")
    from core.storycore.ingest import _hash_file
    digest = _hash_file(source)
    cache_root = Path(cache_dir or os.path.join(data_dir(), "explainer_cache"))
    cache_root.mkdir(parents=True, exist_ok=True)
    cache_path = cache_root / f"{digest}.analysis.json"
    if use_cache and cache_path.is_file():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            if data.get("version") == ANALYSIS_VERSION:
                analysis = Analysis.from_dict(data, str(cache_path),
                                              from_cache=True)
                # Transcription may have been skipped on the cached run.
                if transcribe and not analysis.dialogue and \
                        analysis.probe.get("has_audio") and \
                        any("transcription" in w for w in analysis.warnings):
                    dialogue, warning = transcribe_dialogue(
                        path, whisper_model, language)
                    if dialogue:
                        analysis.dialogue = dialogue
                        analysis.warnings = [
                            w for w in analysis.warnings
                            if "transcription" not in w]
                        _attach_dialogue(analysis)
                        cache_path.write_text(
                            json.dumps(analysis.to_dict(), indent=2),
                            encoding="utf-8")
                _report(progress, "analyze", 0.55,
                        f"Analysis cache hit ({len(analysis.shots)} shots)")
                return analysis
        except (ValueError, KeyError, OSError):
            pass  # stale/corrupt cache: rebuild below

    _report(progress, "analyze", 0.02, "Probing media")
    probe = probe_media(path)
    duration = float(probe["duration"])
    if duration < 1.0:
        raise ExplainerError(
            f"Video is too short to explain ({duration:.2f}s); "
            "need at least 1 second.")
    if probe["width"] <= 0 or probe["height"] <= 0:
        raise ExplainerError(f"Video stream has no picture: {path}")

    samples = _sample_frames(path, duration, sample_fps, progress, cancel)
    if not samples:
        raise ExplainerError(f"Could not decode any frames from {path}.")
    times = [s["t"] for s in samples]
    diffs = [s["diff"] for s in samples]
    cuts = boundaries_from_diffs(times, diffs, duration)
    bounds = [0.0] + cuts + [duration]
    # Merge slivers into the previous shot (flash frames, strobe cuts).
    merged: List[float] = [bounds[0]]
    for point in bounds[1:-1]:
        if point - merged[-1] >= 0.6:
            merged.append(point)
    bounds = merged + [duration]

    _report(progress, "analyze", 0.55, "Mapping audio energy")
    audio_map = audio_energy_map(path, bool(probe["has_audio"]))

    shots: List[Dict[str, Any]] = []
    key_dir = cache_root / f"{digest}_keyframes"
    for i in range(len(bounds) - 1):
        start, end = bounds[i], bounds[i + 1]
        inside = [s for s in samples if start <= s["t"] < end] or \
                 [min(samples, key=lambda s: abs(s["t"] - start))]
        # Representative keyframe: sharp, bright enough, low motion blur,
        # away from the cut edges.
        def key_score(s: Dict[str, Any]) -> float:
            edge = min(s["t"] - start, end - s["t"])
            return (s["sharpness"] * 2.0 + min(s["brightness"], 0.85)
                    - min(s["diff"], 40.0) / 60.0
                    + min(edge, 1.0) * 0.3)
        best = max(inside, key=key_score)
        key_path = key_dir / f"shot_{i:04d}.jpg"
        has_key = _extract_keyframe(path, best["t"], key_path)
        shots.append({
            "id": f"shot_{i:04d}", "index": i,
            "start": round(start, 3), "end": round(end, 3),
            "duration": round(end - start, 3),
            "motion": round(sum(s["diff"] for s in inside)
                            / len(inside) / 64.0, 4),
            "motion_peak": round(max(s["diff"] for s in inside) / 64.0, 4),
            "brightness": round(sum(s["brightness"] for s in inside)
                                / len(inside), 3),
            "sharpness": round(max(s["sharpness"] for s in inside), 3),
            "faces": max(s["faces"] for s in inside),
            "subtitle_score": round(sum(s["subtitle"] for s in inside)
                                    / len(inside), 4),
            "crop_center_x": best["crop_center_x"],
            "crop_center_x_start": inside[0]["crop_center_x"],
            "crop_center_x_end": inside[-1]["crop_center_x"],
            "motion_onset": round(next(
                (s["t"] for s in inside
                 if s["diff"] >= max(8.0, 0.6 * max(
                     x["diff"] for x in inside))),
                best["t"]), 3),
            "keyframe_time": best["t"],
            "keyframe": str(key_path) if has_key else "",
            "hash": best["hash"],
            "audio_energy": round(energy_at(audio_map, start, end), 3),
            "dialogue": "", "dialogue_words": 0,
            "visual": "", "characters": [], "importance": 0.0,
        })
    keep = dedupe_keyframes([s["hash"] for s in shots])
    for shot, kept in zip(shots, keep):
        shot["keyframe_unique"] = bool(kept)

    warnings: List[str] = []
    dialogue: List[Dict[str, Any]] = []
    # Checkpoint before transcription (the slowest, most failure-prone
    # stage) so a killed run resumes from the scan, not from zero.
    checkpoint = Analysis(source=str(source), content_hash=digest,
                          probe=probe, shots=shots, dialogue=[],
                          audio_map=audio_map,
                          warnings=["transcription pending"],
                          cache_path=str(cache_path))
    tmp = cache_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(checkpoint.to_dict(), indent=2),
                   encoding="utf-8")
    os.replace(tmp, cache_path)
    if transcribe and probe["has_audio"]:
        _report(progress, "analyze", 0.62,
                f"Transcribing dialogue ({whisper_model})")
        check_cancel(cancel)
        dialogue, warning = transcribe_dialogue(path, whisper_model, language)
        if warning:
            warnings.append(warning)
    elif not probe["has_audio"]:
        warnings.append("no audio track: visual-only explainer")
    if probe["subtitle_streams"]:
        warnings.append(
            f"{probe['subtitle_streams']} embedded subtitle stream(s) "
            f"({', '.join(probe['subtitle_languages']) or 'unknown'}); "
            "dialogue evidence comes from transcription")
    burned = [s for s in shots if s["subtitle_score"] > 0.06]
    if len(burned) > max(2, len(shots) // 3):
        warnings.append("burned-in subtitles likely present "
                        "(bottom-band text density)")

    analysis = Analysis(source=str(source), content_hash=digest,
                        probe=probe, shots=shots, dialogue=dialogue,
                        audio_map=audio_map, warnings=warnings,
                        cache_path=str(cache_path))
    _attach_dialogue(analysis)
    tmp = cache_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(analysis.to_dict(), indent=2), encoding="utf-8")
    os.replace(tmp, cache_path)
    _report(progress, "analyze", 0.7,
            f"{len(shots)} shots, {len(dialogue)} dialogue segments")
    return analysis


def _attach_dialogue(analysis: Analysis) -> None:
    for shot in analysis.shots:
        texts = [d["text"] for d in analysis.dialogue
                 if float(d["end"]) > shot["start"]
                 and float(d["start"]) < shot["end"]]
        shot["dialogue"] = " ".join(texts)[:600]
        shot["dialogue_words"] = len(shot["dialogue"].split())
