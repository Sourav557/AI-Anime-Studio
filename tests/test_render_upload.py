from core.render.distributed import RemoteRenderWorker, RenderCoordinator


def test_chunked_upload_resumes(tmp_path):
    results = tmp_path / "results"
    coordinator = RenderCoordinator(results_dir=str(results))
    url = coordinator.start()
    try:
        output = tmp_path / "large.mp4"
        payload = b"x" * (2 * 1024 * 1024 + 123)
        output.write_bytes(payload)
        coordinator.add_job({
            "output": str(output), "settings": {},
            "timeline": {"clips": []}})
        job = coordinator.next_job()
        coordinator.append_output(
            job["id"], "large.mp4", payload[:1024 * 1024], 0)
        worker = RemoteRenderWorker(
            url, coordinator.token, lambda _job: None, upload=True)
        worker._upload(job)
        assert coordinator.received(job["id"]) == len(payload)
        saved = results / f"{job['id']}_large.mp4"
        assert saved.read_bytes() == payload
    finally:
        coordinator.stop()
