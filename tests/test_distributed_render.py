import json
import urllib.request

from core.render.distributed import RemoteRenderWorker, RenderCoordinator


def test_two_jobs_complete(tmp_path):
    coordinator = RenderCoordinator()
    url = coordinator.start()
    try:
        outputs = []
        for index in range(2):
            output = str(tmp_path / f"job{index}.mp4")
            outputs.append(output)
            coordinator.add_job({
                "output": output, "settings": {},
                "timeline": {"clips": []},
            })
        rendered = []

        def fake_renderer(job):
            rendered.append(job["output"])
            with open(job["output"], "w", encoding="utf-8") as handle:
                handle.write("ok")

        worker = RemoteRenderWorker(url, coordinator.token, fake_renderer)
        worker.run_once()
        worker.run_once()
        worker.run_once()
        assert len(rendered) == 2
        assert coordinator.status()["counts"]["done"] == 2
    finally:
        coordinator.stop()


def test_wrong_token_rejected(tmp_path):
    coordinator = RenderCoordinator()
    url = coordinator.start()
    try:
        request = urllib.request.Request(
            url + "/api/status", headers={"X-Render-Token": "wrong"})
        try:
            urllib.request.urlopen(request)
            assert False
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
    finally:
        coordinator.stop()


def test_failed_job_is_reported(tmp_path):
    coordinator = RenderCoordinator(max_retries=0)
    url = coordinator.start()
    try:
        coordinator.add_job({
            "output": str(tmp_path / "x.mp4"), "settings": {},
            "timeline": {"clips": []}})

        def fail(_job):
            raise RuntimeError("renderer failed")

        worker = RemoteRenderWorker(url, coordinator.token, fail)
        worker.run_once()
        assert coordinator.status()["counts"]["failed"] == 1
    finally:
        coordinator.stop()

def test_shared_media_validation(tmp_path):
    from core.render.distributed import validate_jobs_media
    existing = tmp_path / "media.png"
    existing.write_bytes(b"x")
    jobs = [{"timeline": {"clips": [{"source_path": str(existing)}]}}]
    assert validate_jobs_media(jobs)["checked"] is True
    jobs = [{"timeline": {"clips": [{"source_path": "relative.png"}]}}]
    try:
        validate_jobs_media(jobs)
        assert False
    except ValueError:
        pass


def test_worker_uploads_output(tmp_path):
    results = tmp_path / "results"
    coordinator = RenderCoordinator(results_dir=str(results))
    url = coordinator.start()
    try:
        output = str(tmp_path / "worker.mp4")
        coordinator.add_job({
            "output": output, "settings": {},
            "timeline": {"clips": []}})

        def renderer(job):
            open(job["output"], "wb").write(b"video")

        worker = RemoteRenderWorker(
            url, coordinator.token, renderer, upload=True)
        worker.run_once()
        assert coordinator.status()["counts"]["done"] == 1
        assert any(results.iterdir())
    finally:
        coordinator.stop()
