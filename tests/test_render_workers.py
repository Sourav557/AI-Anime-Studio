import urllib.error
import urllib.request

from core.render.distributed import RenderCoordinator


def test_worker_issue_and_revoke():
    coordinator = RenderCoordinator()
    url = coordinator.start()
    try:
        token = coordinator.issue_worker("gpu2")
        assert coordinator.worker_name(token) == "gpu2"
        request = urllib.request.Request(
            url + "/api/jobs/next", headers={"X-Render-Token": token})
        urllib.request.urlopen(request)
        coordinator.revoke_worker(token)
        request = urllib.request.Request(
            url + "/api/jobs/next", headers={"X-Render-Token": token})
        try:
            urllib.request.urlopen(request)
            assert False
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
    finally:
        coordinator.stop()


def test_audit_records_claim():
    coordinator = RenderCoordinator()
    url = coordinator.start()
    try:
        coordinator.add_job({
            "output": "x", "timeline": {"clips": []}})
        request = urllib.request.Request(
            url + "/api/jobs/next",
            headers={"X-Render-Token": coordinator.worker_token})
        urllib.request.urlopen(request)
        events = [row["event"] for row in coordinator.audit]
        assert "job_claimed" in events
        assert coordinator.jobs[0]["worker"] == "default"
    finally:
        coordinator.stop()
