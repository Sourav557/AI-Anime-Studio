import json

from core.project import Project
from core.trust.disclosure import write_sidecar
from core.trust.signing import (
    sign_sidecar, verify_sidecar,
)


def test_sign_and_verify_sidecar(tmp_path):
    media = tmp_path / "out.mp4"
    media.write_bytes(b"media")
    project = Project(name="signed", source_type="comic", source_files=[])
    project_path = str(tmp_path / "project.json")
    sidecar = write_sidecar(project, str(media))
    assert sign_sidecar(project_path, sidecar)
    assert verify_sidecar(project_path, sidecar)


def test_tampered_sidecar_fails(tmp_path):
    media = tmp_path / "out.mp4"
    media.write_bytes(b"media")
    project = Project(name="signed", source_type="comic", source_files=[])
    project_path = str(tmp_path / "project.json")
    sidecar = write_sidecar(project, str(media))
    sign_sidecar(project_path, sidecar)
    payload = json.loads(open(sidecar, encoding="utf-8").read())
    payload["disclosure"] = "tampered"
    open(sidecar, "w", encoding="utf-8").write(json.dumps(payload))
    assert not verify_sidecar(project_path, sidecar)
