"""Read-only local HTTP server for review packages."""
from __future__ import annotations

import http.server
import os
import secrets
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

    @property
    def url(self) -> str:
        if self._server is None:
            raise RuntimeError("server is not running")
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}/{self.token}/"

    def stop(self) -> None:
        if self._server is None:
            return
        self._server.shutdown()
        self._server.server_close()
        self._server = None
        self._thread = None
