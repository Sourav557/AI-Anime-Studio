"""Child process entry for the plugin host."""
from __future__ import annotations

import importlib.util
import json
import os
import sys


def main() -> int:
    plugin_dir, request_path, response_path = sys.argv[1:4]
    try:
        with open(request_path, encoding="utf-8") as handle:
            request = json.load(handle)
        with open(os.path.join(plugin_dir, "manifest.json"),
                  encoding="utf-8") as handle:
            manifest = json.load(handle)
        entry = os.path.abspath(
            os.path.join(plugin_dir, str(manifest.get("entry", ""))))
        if not entry.startswith(os.path.abspath(plugin_dir) + os.sep):
            raise ValueError("plugin entry escapes its directory")
        spec = importlib.util.spec_from_file_location("plugin_entry", entry)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        handler = getattr(module, "handle", None)
        if not callable(handler):
            raise ValueError("plugin entry must define handle(payload)")
        result = handler(request)
        payload = {"ok": True, "result": result}
    except Exception as exc:
        payload = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    with open(response_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
