import json
import urllib.error
import urllib.request

from core.render.distributed import RenderCoordinator


def _post(url, token, path="/api/jobs"):
    request = urllib.request.Request(
        url + path,
        data=json.dumps({"output": "x", "timeline": {}}).encode(),
        headers={"X-Admin-Token": token,
                 "Content-Type": "application/json"}, method="POST")
    try:
        return urllib.request.urlopen(request).status
    except urllib.error.HTTPError as exc:
        return exc.code


def test_admin_and_worker_tokens_are_separate():
    coordinator = RenderCoordinator()
    url = coordinator.start()
    try:
        assert coordinator.admin_token != coordinator.worker_token
        assert _post(url, coordinator.worker_token) == 401
        assert _post(url, coordinator.admin_token) == 201
        request = urllib.request.Request(
            url + "/api/jobs/next",
            headers={"X-Render-Token": coordinator.admin_token})
        try:
            urllib.request.urlopen(request)
            assert False
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
    finally:
        coordinator.stop()
