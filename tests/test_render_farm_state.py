import os

from core.render.distributed import RemoteRenderWorker, RenderCoordinator


def test_retry_and_restart_state(tmp_path):
    state = str(tmp_path / "jobs.json")
    output = str(tmp_path / "out.mp4")
    coordinator = RenderCoordinator(
        state_path=state, max_retries=1)
    url = coordinator.start()
    try:
        coordinator.add_job({
            "output": output, "settings": {},
            "timeline": {"clips": []}})

        def fail(_job):
            raise RuntimeError("first attempt")

        RemoteRenderWorker(url, coordinator.token, fail).run_once()
        assert coordinator.status()["counts"]["queued"] == 1
    finally:
        coordinator.stop()

    restored = RenderCoordinator(state_path=state, max_retries=1)
    assert restored.status()["counts"]["queued"] == 1
    url = restored.start()
    try:
        RemoteRenderWorker(
            url, restored.token,
            lambda job: open(job["output"], "w").write("ok")).run_once()
        assert restored.status()["counts"]["done"] == 1
    finally:
        restored.stop()
