import hashlib

from core.render.distributed import RemoteRenderWorker, RenderCoordinator


def test_worker_checksum_matches(tmp_path):
    payload = b"video-data" * 100
    coordinator = RenderCoordinator(results_dir=str(tmp_path / "results"))
    url = coordinator.start()
    try:
        coordinator.add_job({
            "output": str(tmp_path / "w.mp4"), "settings": {},
            "timeline": {"clips": []}})
        worker = RemoteRenderWorker(
            url, coordinator.token,
            lambda job: open(job["output"], "wb").write(payload),
            upload=True)
        worker.run_once()
        assert coordinator.status()["counts"]["done"] == 1
    finally:
        coordinator.stop()


def test_checksum_mismatch_fails(tmp_path):
    coordinator = RenderCoordinator(
        results_dir=str(tmp_path / "results"), max_retries=0)
    url = coordinator.start()
    try:
        coordinator.add_job({
            "output": str(tmp_path / "x.mp4"), "settings": {},
            "timeline": {"clips": []}})
        job = coordinator.next_job()
        coordinator.append_output(job["id"], "x.mp4", b"wrong", 0)
        coordinator.complete(
            job["id"], True, "",
            hashlib.sha256(b"expected").hexdigest())
        assert coordinator.status()["counts"]["failed"] == 1
        assert "checksum" in coordinator.jobs[0]["error"]
    finally:
        coordinator.stop()
