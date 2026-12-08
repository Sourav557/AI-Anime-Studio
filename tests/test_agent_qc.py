"""Export QC catches missing streams, duration and audio problems."""
import subprocess

from core.agent.qc import inspect_export, repair_export
from core.ffmpeg_utils import tool_path


def _make(path, with_audio=True):
    command = [tool_path("ffmpeg"), "-y", "-f", "lavfi",
               "-i", "color=c=black:s=160x90:d=1:r=25"]
    if with_audio:
        command += ["-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-shortest", "-c:v", "libx264", "-c:a", "aac"]
    command += [str(path)]
    subprocess.run(command, check=True, capture_output=True)


def test_qc_accepts_valid_export(tmp_path):
    path = tmp_path / "ok.mp4"
    _make(path, True)
    report = inspect_export(str(path), expected_duration=1.0,
                            expected_width=160, expected_height=90)
    assert report.ok, [issue.message for issue in report.issues]
    assert report.video["width"] == 160
    assert report.audio["sample_rate"] >= 32000


def test_qc_rejects_missing_audio_and_duration(tmp_path):
    path = tmp_path / "silent.mp4"
    _make(path, False)
    report = inspect_export(str(path), expected_duration=5.0)
    assert not report.ok
    codes = {issue.code for issue in report.issues}
    assert "audio" in codes
    assert "duration_mismatch" in codes


def test_qc_rejects_missing_file(tmp_path):
    report = inspect_export(str(tmp_path / "nope.mp4"))
    assert not report.ok
    assert report.issues[0].code == "missing"


def test_qc_repairs_short_audio(tmp_path):
    path = tmp_path / "drift.mp4"
    command = [tool_path("ffmpeg"), "-y",
               "-f", "lavfi", "-i", "color=c=black:s=160x90:d=2:r=25",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
               "-t", "2", "-c:v", "libx264", "-c:a", "aac", str(path)]
    subprocess.run(command, check=True, capture_output=True)
    broken = inspect_export(str(path))
    assert not broken.ok
    repaired = repair_export(str(path))
    assert repaired.ok, [issue.message for issue in repaired.issues]
    assert abs((repaired.audio.get("duration", 0) -
                repaired.video.get("duration", 0))) < 0.2
