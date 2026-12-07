import json
import subprocess

from core.trust.c2pa_signing import (
    C2paIdentity, generate_test_identity, sign_file,
)


def make_video(path):
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        "color=c=black:s=320x180:d=1", "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-t", "1", str(path),
    ], check=True, capture_output=True)


def test_sign_and_read_c2pa_manifest(tmp_path):
    source = tmp_path / "source.mp4"
    make_video(source)
    identity = generate_test_identity(str(tmp_path / "identity"))
    signed = tmp_path / "signed.mp4"
    result = sign_file(str(source), str(signed), identity, "test clip")
    assert signed.exists()
    assert result["trusted"] is False
    manifest = json.loads(result["manifest"])
    assert manifest


def test_identity_files_exist(tmp_path):
    identity = generate_test_identity(str(tmp_path))
    assert C2paIdentity(identity.cert_path, identity.key_path)
    assert open(identity.cert_path).read().startswith("-----BEGIN CERTIFICATE")
