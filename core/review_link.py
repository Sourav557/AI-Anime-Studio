"""Read-only local HTTP server for review packages."""
from __future__ import annotations

import http.server
import os
import secrets
import socket
import threading
from urllib.parse import unquote, urlparse


class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, root="", token="", **kwargs):
        self._root = os.path.abspath(root)
        self._token = token
        super().__init__(*args, directory=self._root, **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        prefix = f"/{self._token}/"
        if not parsed.path.startswith(prefix):
            self.send_error(404)
            return
        relative = unquote(parsed.path[len(prefix):])
        if not relative or relative == "index.html":
            if os.path.exists(os.path.join(self._root, "index.html")):
                relative = "index.html"
            elif os.path.exists(os.path.join(self._root, "review.html")):
                relative = "review.html"
            else:
                relative = "index.html"
        target = os.path.abspath(os.path.join(self._root, relative))
        if not target.startswith(self._root + os.sep) and target != self._root:
            self.send_error(404)
            return
        if os.path.isdir(target):
            target = os.path.join(target, "index.html")
        if not os.path.exists(target):
            self.send_error(404)
            return
        self.path = "/" + relative
        super().do_GET()

    def do_POST(self):
        import json
        from datetime import datetime, timezone
        parsed = urlparse(self.path)
        expected = f"/{self._token}/api/comments"
        if parsed.path != expected:
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
            text = str(payload.get("text", "")).strip()
            if not text:
                raise ValueError("comment text is required")
            moment = float(payload.get("time", 0.0))
            author = str(payload.get("author", "reviewer"))[:80]
        except (ValueError, TypeError) as exc:
            self.send_error(400, str(exc))
            return
        path = os.path.join(self._root, "review.json")
        data = {"comments": [], "approvals": []}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict):
                    data.update(loaded)
                elif isinstance(loaded, list):
                    data["comments"] = loaded
            except (OSError, ValueError):
                pass
        data.setdefault("comments", []).append({
            "id": secrets.token_hex(8), "time": moment, "text": text,
            "author": author, "resolved": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        body = json.dumps({"ok": True, "comments": len(data["comments"])})
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, *args):
        return


class ReviewLinkServer:
    def __init__(self, root: str, token: str = "", host: str = "127.0.0.1"):
        self.root = os.path.abspath(root)
        self.token = token or secrets.token_urlsafe(12)
        self.host = host
        self._server = None
        self._thread = None

    def start(self, port: int = 0) -> str:
        if self._server is not None:
            raise RuntimeError("server already running")
        handler = lambda *args, **kwargs: _Handler(
            *args, root=self.root, token=self.token, **kwargs)
        self._server = http.server.ThreadingHTTPServer(
            (self.host, int(port)), handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def _public_host(self) -> str:
        if self.host not in ("0.0.0.0", "::"):
            return self.host
        try:
            addresses = socket.gethostbyname_ex(socket.gethostname())[2]
            for address in addresses:
                if not address.startswith("127."):
                    return address
        except OSError:
            pass
        return "127.0.0.1"

    @property
    def url(self) -> str:
        if self._server is None:
            raise RuntimeError("server is not running")
        _host, port = self._server.server_address[:2]
        return f"http://{self._public_host()}:{port}/{self.token}/"

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        self._thread = None
