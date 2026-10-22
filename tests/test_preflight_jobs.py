"""Tests for preflight checks and job queue."""
import pytest
from core.preflight import run_preflight_checks
from core.jobs import JobQueue

def test_preflight_checks():
    res = run_preflight_checks()
    assert "ffmpeg" in res
    assert "ffprobe" in res
    assert "disk_ok" in res

def test_job_queue():
    jq = JobQueue(max_workers=1)
    results = []
    def dummy_task(val):
        results.append(val)

    job = jq.add_job("test_job", dummy_task, 42)
    # wait briefly for background thread
    import time
    time.sleep(0.5)
    assert job.status == "completed"
    assert 42 in results
    jq.shutdown()
