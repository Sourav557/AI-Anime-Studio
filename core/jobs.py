"""Job runner with progress callback and cancellation support."""
import threading
from typing import Any, Callable, Optional

class JobRunner:
    def __init__(self):
        self.cancel_event = threading.Event()
        self.is_running = False

    def run(
        self,
        func: Callable[..., Any],
        on_progress: Optional[Callable[[float], None]] = None,
        on_complete: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        *args: Any,
        **kwargs: Any
    ) -> threading.Thread:
        self.cancel_event.clear()
        self.is_running = True

        def worker():
            try:
                def progress_proxy(val: float):
                    if self.cancel_event.is_set():
                        raise InterruptedError("Job cancelled by user.")
                    if on_progress:
                        on_progress(val)

                # Inject cancel_event and on_progress if supported
                if "cancel_event" in func.__code__.co_varnames:
                    kwargs["cancel_event"] = self.cancel_event
                if "on_progress" in func.__code__.co_varnames:
                    kwargs["on_progress"] = progress_proxy

                result = func(*args, **kwargs)
                self.is_running = False
                if on_complete:
                    on_complete(result)
            except Exception as e:
                self.is_running = False
                if on_error:
                    on_error(e)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    def cancel(self):
        self.cancel_event.set()
        self.is_running = False
