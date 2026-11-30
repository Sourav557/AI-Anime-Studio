import os

from core.editor.proxy import proxy_manifest, proxy_path, proxy_status


def test_missing_proxy(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"not-video")
    project = str(tmp_path / "project.json")
    status = proxy_status(project, str(source), 540)
    assert status["state"] == "missing"


def test_building_marker(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"not-video")
    project = str(tmp_path / "project.json")
    destination = proxy_path(project, str(source), 540)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    open(destination + ".building", "w").close()
    assert proxy_status(project, str(source), 540)["state"] == "building"


def test_manifest_counts(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"not-video")
    project = str(tmp_path / "project.json")
    manifest = proxy_manifest(project, [str(source)], 540)
    assert manifest["total"] == 1
    assert manifest["missing"] == 1
