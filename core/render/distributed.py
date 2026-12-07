"""LAN render coordinator and worker protocol.

Media paths in jobs must be visible to workers (shared drive/UNC).
This is a job queue, not a file-transfer service.
"""
from __future__ import annotations

import http.server
import json
import os
import secrets
import ssl
import tempfile
import tempfile
import threading
import time
import urllib.request
import uuid
from urllib.parse import urlparse


class _Handler(http.server.BaseHTTPRequestHandler):
    def __init__(self, *args, coordinator=None, **kwargs):
        self.coordinator = coordinator
        super().__init__(*args, **kwargs)

    def _worker_name(self):
        return self.coordinator.worker_name(
            self.headers.get("X-Render-Token", ""))

    def _authorized(self) -> bool:
        return self._worker_name() is not None

    def _admin(self) -> bool:
        return (self.headers.get("X-Admin-Token", "")
                == self.coordinator.admin_token)

    def _json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._authorized():
            self._json(401, {"error": "unauthorized"})
            return
        path = urlparse(self.path).path
        if path == "/api/jobs/next":
            self._json(200, self.coordinator.next_job(
                self._worker_name() or ""))
        elif path == "/api/workers":
            if not self._admin():
                self._json(401, {"error": "admin token required"})
                return
            self._json(200, {"workers": self.coordinator.workers_list(),
                             "audit": self.coordinator.audit})
        elif path == "/api/audit":
            if not self._admin():
                self._json(401, {"error": "admin token required"})
                return
            self._json(200, {"audit": self.coordinator.audit})
        elif path == "/api/status":
            self._json(200, self.coordinator.status())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/jobs":
            if not self._admin():
                self._json(401, {"error": "admin token required"})
                return
        elif not self._authorized():
            self._json(401, {"error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if path.startswith("/api/jobs/") and path.endswith("/output"):
            job_id = path[len("/api/jobs/"):-len("/output")]
            filename = os.path.basename(
                self.headers.get("X-Filename", "output.mp4"))
            offset = int(self.headers.get("X-Offset", "0"))
            data = self.rfile.read(length)
            try:
                target = self.coordinator.append_output(
                    job_id, filename, data, offset,
                    self._worker_name() or "")
            except ValueError as exc:
                self._json(409, {"error": str(exc),
                                 "received": self.coordinator.received(job_id)})
                return
            self._json(200, {"ok": True, "path": target,
                             "received": self.coordinator.received(job_id)})
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            self._json(400, {"error": "invalid json"})
            return
        if path == "/api/workers":
            if not self._admin():
                self._json(401, {"error": "admin token required"})
                return
            token = self.coordinator.issue_worker(
                str(payload.get("name", "worker")))
            self._json(201, {"token": token})
        elif path == "/api/workers/revoke":
            if not self._admin():
                self._json(401, {"error": "admin token required"})
                return
            self.coordinator.revoke_worker(str(payload.get("token", "")))
            self._json(200, {"ok": True})
        elif path == "/api/jobs":
            self._json(201, self.coordinator.add_job(payload))
        elif path.startswith("/api/jobs/") and path.endswith("/complete"):
            job_id = path[len("/api/jobs/"):-len("/complete")]
            self.coordinator.complete(
                job_id, bool(payload.get("ok", False)),
                str(payload.get("error", "")),
                str(payload.get("sha256", "")),
                self._worker_name() or "")
            self._json(200, {"ok": True})
        else:
            self._json(404, {"error": "not found"})

    def log_message(self, *args):
        return


def validate_jobs_media(jobs) -> dict:
    """Check that every source path is absolute and locally readable."""
    missing = []
    relative = []
    for job in jobs:
        timeline = job.get("timeline", {}) if isinstance(job, dict) else {}
        for clip in timeline.get("clips", []) or []:
            path = str(clip.get("source_path", "") or "")
            if not path:
                continue
            if not os.path.isabs(path):
                relative.append(path)
            elif not os.path.exists(path):
                missing.append(path)
    if relative or missing:
        raise ValueError(
            "media paths must be absolute and readable on every worker; "
            f"relative={len(relative)}, missing={len(missing)}")
    return {"jobs": len(jobs), "checked": True}


class RenderCoordinator:
    def __init__(self, host: str = "127.0.0.1", token: str = "",
                 tls: bool = False, state_path: str = "",
                 max_retries: int = 1, results_dir: str = "",
                 admin_token: str = ""):
        self.host = host
        self.tls = bool(tls)
        self.cert_path = ""
        self.token = token or secrets.token_urlsafe(18)
        self.worker_token = self.token
        self.admin_token = admin_token or secrets.token_urlsafe(18)
        self.workers = {self.worker_token: {"name": "default",
                                          "active": True}}
        self.audit: list[dict] = []
        self.max_retries = max(0, int(max_retries))
        if results_dir:
            self.results_dir = results_dir
        else:
            from core.paths import data_dir
            self.results_dir = os.path.join(
                data_dir(), "render_farm", "results")
        os.makedirs(self.results_dir, exist_ok=True)
        self.jobs: list[dict] = []
        self.state_path = state_path
        if self.state_path:
            self._load_state()
        self.workers.setdefault(
            self.worker_token, {"name": "default", "active": True})
        self._lock = threading.Lock()
        self._server = None
        self._thread = None

    def start(self, port: int = 0) -> str:
        handler = lambda *args, **kwargs: _Handler(
            *args, coordinator=self, **kwargs)
        self._server = http.server.ThreadingHTTPServer(
            (self.host, int(port)), handler)
        if self.tls:
            from core.render.tls import ensure_certificate
            cert_path, key_path = ensure_certificate()
            self.cert_path = cert_path
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert_path, key_path)
            self._server.socket = context.wrap_socket(
                self._server.socket, server_side=True)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True)
        self._thread.start()
        host, actual = self._server.server_address[:2]
        if host in ("0.0.0.0", "::"):
            import socket
            try:
                host = socket.gethostbyname(socket.gethostname())
            except OSError:
                host = "127.0.0.1"
        scheme = "https" if self.tls else "http"
        return f"{scheme}://{host}:{actual}"

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def add_job(self, payload: dict) -> dict:
        if not isinstance(payload.get("timeline"), dict):
            raise ValueError("timeline object is required")
        if not payload.get("output"):
            raise ValueError("output path is required")
        row = {
            "id": uuid.uuid4().hex,
            "output": str(payload["output"]),
            "settings": dict(payload.get("settings", {})),
            "attempts": 0, "received": 0,
            "timeline": payload["timeline"],
            "status": "queued", "worker": "",
            "error": "",
        }
        with self._lock:
            self.jobs.append(row)
            self._save_state()
        return {"id": row["id"], "status": "queued"}

    def worker_name(self, token: str):
        entry = self.workers.get(token)
        return entry["name"] if entry and entry.get("active") else None

    def issue_worker(self, name: str) -> str:
        token = secrets.token_urlsafe(18)
        self.workers[token] = {"name": str(name)[:80], "active": True}
        self._audit("worker_issued", detail=str(name)[:80])
        return token

    def revoke_worker(self, token: str) -> None:
        if token in self.workers:
            self.workers[token]["active"] = False
            self._audit("worker_revoked",
                        detail=self.workers[token]["name"])

    def workers_list(self) -> list[dict]:
        return [{"name": entry["name"], "active": entry["active"],
                 "token": token}
                for token, entry in self.workers.items()]

    def _audit(self, event: str, job_id: str = "", worker: str = "",
               detail: str = "") -> None:
        self.audit.append({
            "time": time.time(), "event": event, "job_id": job_id,
            "worker": worker, "detail": detail})
        self.audit = self.audit[-1000:]
        self._save_state()

    def next_job(self, worker: str = "") -> dict:
        with self._lock:
            for row in self.jobs:
                if row["status"] == "queued":
                    row["status"] = "running"
                    row["worker"] = worker
                    self._audit("job_claimed", row["id"], worker)
                    self._save_state()
                    return dict(row, timeline=row["timeline"])
        return {}

    def received(self, job_id: str) -> int:
        with self._lock:
            for row in self.jobs:
                if row["id"] == job_id:
                    return int(row.get("received", 0))
        return 0

    def append_output(self, job_id: str, filename: str,
                      data: bytes, offset: int, worker: str = "") -> str:
        with self._lock:
            row = next((item for item in self.jobs
                        if item["id"] == job_id), None)
            if row is None:
                raise ValueError("unknown job")
            if offset != int(row.get("received", 0)):
                raise ValueError("offset mismatch")
            target = os.path.join(
                self.results_dir, f"{job_id}_{filename}")
            mode = "ab" if offset else "wb"
            with open(target, mode) as handle:
                handle.write(data)
            row["received"] = offset + len(data)
            row["result"] = target
            self._audit("output_chunk", job_id, worker,
                        f"{row['received']} bytes")
            self._save_state()
            return target

    def complete_output(self, job_id: str, path: str) -> None:
        with self._lock:
            for row in self.jobs:
                if row["id"] == job_id:
                    row["result"] = path
                    return

    def complete(self, job_id: str, ok: bool, error: str = "",
                 sha256: str = "", worker: str = "") -> None:
        with self._lock:
            for row in self.jobs:
                if row["id"] == job_id:
                    if ok and sha256:
                        import hashlib
                        result = str(row.get("result", ""))
                        if not result or not os.path.exists(result):
                            ok = False
                            error = "missing output for checksum"
                        else:
                            digest = hashlib.sha256(
                                open(result, "rb").read()).hexdigest()
                            if digest != sha256:
                                ok = False
                                error = "output checksum mismatch"
                    if ok:
                        row["status"] = "done"
                    else:
                        row["attempts"] = int(row.get("attempts", 0)) + 1
                        row["status"] = ("queued" if row["attempts"]
                                         <= self.max_retries else "failed")
                    row["error"] = error
                    self._audit("job_done" if ok else "job_failed",
                                job_id, worker, error)
                    self._save_state()
                    return

    def _load_state(self):
        if not os.path.exists(self.state_path):
            return
        try:
            with open(self.state_path, encoding="utf-8") as handle:
                data = json.load(handle)
            jobs = data.get("jobs", [])
            if isinstance(jobs, list):
                self.jobs = jobs
            workers = data.get("workers", {})
            if isinstance(workers, dict) and workers:
                self.workers = workers
            audit = data.get("audit", [])
            if isinstance(audit, list):
                self.audit = audit
        except (OSError, ValueError):
            self.jobs = []

    def _save_state(self):
        if not self.state_path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.state_path)),
                    exist_ok=True)
        fd, temp = tempfile.mkstemp(
            dir=os.path.dirname(os.path.abspath(self.state_path)),
            suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"jobs": self.jobs, "workers": self.workers,
                           "audit": self.audit}, handle, indent=2)
            os.replace(temp, self.state_path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def status(self) -> dict:
        with self._lock:
            counts = {}
            for row in self.jobs:
                counts[row["status"]] = counts.get(row["status"], 0) + 1
            return {"total": len(self.jobs), "counts": counts}


class RemoteRenderWorker:
    def __init__(self, coordinator_url: str, token: str,
                 renderer=None, poll_seconds: float = 0.2,
                 ca_file: str = "", upload: bool = False):
        self.coordinator_url = coordinator_url.rstrip("/")
        self.token = token
        self.ca_file = ca_file
        self.upload = bool(upload)
        self.poll_seconds = poll_seconds
        self.renderer = renderer or self._default_renderer

    def _request(self, method: str, path: str, payload=None) -> dict:
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            self.coordinator_url + path, data=data,
            headers={"X-Render-Token": self.token,
                     "Content-Type": "application/json"}, method=method)
        context = None
        if self.ca_file:
            context = ssl.create_default_context(cafile=self.ca_file)
        with urllib.request.urlopen(
                request, timeout=30, context=context) as response:
            return json.loads(response.read() or b"{}")

    @staticmethod
    def _default_renderer(job: dict) -> None:
        from core.editor.model import Timeline
        from core.editor.render import render_timeline
        timeline = Timeline.from_dict(job["timeline"])
        render_timeline(timeline, job["output"], job["settings"])

    def _upload(self, job: dict) -> str:
        import hashlib
        digest = hashlib.sha256()
        block = 1024 * 1024
        context = None
        if self.ca_file:
            context = ssl.create_default_context(cafile=self.ca_file)
        with open(job["output"], "rb") as handle:
            offset = 0
            while True:
                data = handle.read(block)
                if not data:
                    break
                digest.update(data)
                request = urllib.request.Request(
                    self.coordinator_url + f"/api/jobs/{job['id']}/output",
                    data=data,
                    headers={"X-Render-Token": self.token,
                             "X-Filename": os.path.basename(job["output"]),
                             "X-Offset": str(offset),
                             "Content-Type": "application/octet-stream"},
                    method="POST")
                try:
                    with urllib.request.urlopen(
                            request, timeout=120, context=context) as response:
                        response.read()
                    offset += len(data)
                except urllib.error.HTTPError as exc:
                    if exc.code != 409:
                        raise
                    received = json.loads(exc.read() or b"{}").get(
                        "received", 0)
                    handle.seek(int(received))
                    offset = int(received)
        return digest.hexdigest()

    def run_once(self) -> bool:
        job = self._request("GET", "/api/jobs/next")
        if not job:
            return False
        if self.upload:
            job = dict(job)
            job["output"] = os.path.join(
                tempfile.gettempdir(),
                "aas_render_" + os.path.basename(job["output"]))
        try:
            self.renderer(job)
            checksum = self._upload(job) if self.upload else ""
            self._request("POST", f"/api/jobs/{job['id']}/complete",
                          {"ok": True, "sha256": checksum})
        except Exception as exc:
            self._request("POST", f"/api/jobs/{job['id']}/complete",
                          {"ok": False, "error": str(exc)})
        return True

    def run_forever(self):
        while True:
            if not self.run_once():
                time.sleep(self.poll_seconds)

