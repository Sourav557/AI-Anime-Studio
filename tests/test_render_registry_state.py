from core.render.distributed import RenderCoordinator


def test_workers_and_audit_persist(tmp_path):
    state = str(tmp_path / "jobs.json")
    first = RenderCoordinator(state_path=state)
    token = first.issue_worker("gpu2")
    first.add_job({"output": "x", "timeline": {"clips": []}})
    second = RenderCoordinator(state_path=state)
    assert second.worker_name(token) == "gpu2"
    assert second.status()["total"] == 1
    assert any(row["event"] == "worker_issued" for row in second.audit)
    second.revoke_worker(token)
    third = RenderCoordinator(state_path=state)
    assert third.worker_name(token) is None
