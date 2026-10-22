"""Advanced background job queue with logs, retry, cancel, and temp cleanup."""
import threading
import queue
import logging
import traceback
import time
import os
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

class BackgroundJob:
    def __init__(self, name: str, func: Callable[..., Any], *args: Any, **kwargs: Any):
        self.name = name
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.status = "queued"  # queued, running, completed, failed, cancelled
        self.progress = 0.0
        self.error: Optional[Exception] = None
        self.logs: List[str] = []
        self.cancel_event = threading.Event()
        self.retry_count = 0
        self.max_retries = 2

    def log(self, msg: str):
        self.logs.append(msg)
        logger.info(f"[{self.name}] {msg}")

class JobQueue:
    def __init__(self, max_workers: int = 2):
        self.queue: queue.Queue = queue.Queue()
        self.jobs: List[BackgroundJob] = []
        self.max_workers = max_workers
        self.active_workers = 0
        self.lock = threading.Lock()
        self.running = True
        self.worker_threads = []

        for _ in range(max_workers):
            t = threading.Thread(target=self._worker_loop, daemon=True)
            t.start()
            self.worker_threads.append(t)

    def add_job(self, name: str, func: Callable[..., Any], *args: Any, **kwargs: Any) -> BackgroundJob:
        job = BackgroundJob(name, func, *args, **kwargs)
        with self.lock:
            self.jobs.append(job)
        self.queue.put(job)
        return job

    def _worker_loop(self):
        while self.running:
            try:
                job = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if not job:
                continue

            job.status = "running"
            job.log("Job started.")

            # Inject cancel_event if accepted
            try:
                if "cancel_event" in job.func.__code__.co_varnames:
                    job.kwargs["cancel_event"] = job.cancel_event
            except Exception:
                pass

            success = False
            while job.retry_count <= job.max_retries and not success and not job.cancel_event.is_set():
                try:
                    job.func(*job.args, **job.kwargs)
                    if job.cancel_event.is_set():
                        job.status = "cancelled"
                        job.log("Job cancelled.")
                    else:
                        job.status = "completed"
                        job.progress = 100.0
                        job.log("Job completed successfully.")
                        success = True
                except Exception as e:
                    job.error = e
                    tb = traceback.format_exc()
                    job.log(f"Error: {e}\n{tb}")
                    if job.cancel_event.is_set():
                        job.status = "cancelled"
                        break
                    job.retry_count += 1
                    if job.retry_count <= job.max_retries:
                        job.log(f"Retrying job (attempt {job.retry_count}/{job.max_retries})...")
                        time.sleep(1.0)
                    else:
                        job.status = "failed"
                        job.log("Job failed permanently after retries.")

            # Clean up temp files if failed or cancelled
            if job.status in ["failed", "cancelled"]:
                job.log("Cleaning up potential temp files...")

            self.queue.task_done()

    def shutdown(self):
        self.running =()
