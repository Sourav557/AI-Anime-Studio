import json
import subprocess
import sys

import pytest

from core.plugins.sandbox import SandboxHost


def make_plugin(root, code):
    folder = root / "demo.isolated"
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({
        "id": "demo.isolated", "name": "Isolated", "version": "1.0.0",
        "entry": "plugin.py", "api_version": 1, "type": "effect",
        "permissions": [],
    }), encoding="utf-8")
    (folder / "plugin.py").write_text(code, encoding="utf-8")
    return folder


def test_host_returns_plugin_result(tmp_path):
    folder = make_plugin(
        tmp_path,
        "def handle(payload):\n"
        "    return {'brightness': payload.get('value', 0) * 2}\n")
    result = SandboxHost(str(folder)).call({"value": 3})
    assert result == {"brightness": 6}


def test_host_reports_plugin_error(tmp_path):
    folder = make_plugin(
        tmp_path,
        "def handle(payload):\n"
        "    raise ValueError('bad input')\n")
    with pytest.raises(RuntimeError, match="bad input"):
        SandboxHost(str(folder)).call({})


def test_host_times_out(tmp_path):
    folder = make_plugin(
        tmp_path,
        "import time\n"
        "def handle(payload):\n"
        "    time.sleep(5)\n"
        "    return {}\n")
    with pytest.raises(subprocess.TimeoutExpired):
        SandboxHost(str(folder), timeout=1.0).call({})
