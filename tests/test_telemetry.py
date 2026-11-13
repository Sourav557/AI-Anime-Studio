"""Tests for opt-in local telemetry."""
from core import telemetry


def test_telemetry_is_off_by_default_and_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(telemetry, "telemetry_dir", lambda: tmp_path)
    telemetry.set_enabled(False)
    telemetry.record("export_success")
    assert telemetry.snapshot().get("counters") == {}

    telemetry.set_enabled(True)
    for _ in range(5):
        telemetry.record("export_success")
    for index in range(120):
        telemetry.record("playback", str(index))
    data = telemetry.snapshot()
    assert telemetry.is_enabled() is True
    assert data["counters"]["export_success"] == 5
    assert len(data["events"]) <= 100
    telemetry.set_enabled(False)
