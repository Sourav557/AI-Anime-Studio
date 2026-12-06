"""Out-of-process plugin host.

This isolates plugin crashes and runaway work from the editor process. It is
NOT a security sandbox: the child still runs as the current user.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile


def host_script() -> str:
    return os.path.join(os.path.dirname(__file__), "_host.py")


class SandboxHost:
    def __init__(self, plugin_dir: str, timeout: float = 10.0):
        self.plugin_dir = os.path.abspath(plugin_dir)
        self.timeout = float(timeout)

    def call(self, payload: dict) -> dict:
        with tempfile.TemporaryDirectory(prefix="aas_plugin_") as folder:
            request = os.path.join(folder, "request.json")
            response = os.path.join(folder, "response.json")
            with open(request, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            env = {
                "PATH": os.environ.get("PATH", ""),
                "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "TEMP": folder,
                "TMP": folder,
            }
            process = subprocess.run(
                [sys.executable, "-I", "-u", host_script(),
                 self.plugin_dir, request, response],
                cwd=folder, env=env, capture_output=True,
                timeout=self.timeout)
            if not os.path.exists(response):
                message = (process.stderr or b"").decode(
                    "utf-8", "replace")[-500:]
                raise RuntimeError(
                    f"plugin produced no response: {message}")
            with open(response, encoding="utf-8") as handle:
                result = json.load(handle)
            if not result.get("ok"):
                raise RuntimeError(str(result.get("error", "plugin failed")))
            return result.get("result", {})
