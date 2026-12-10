"""Run slow work on a background thread and talk back to the UI thread through a queue."""

from __future__ import annotations

import queue
import threading
from typing import Any, Callable


class BackgroundTask:
    """``start(work, ...)`` runs ``work(progress, cancelled)`` off the UI thread.

    ``progress(*args)`` may be called from the worker; ``on_progress`` receives the latest call on the UI thread.
    """

    def __init__(self, widget):
        self.widget = widget
        self.queue: queue.Queue = queue.Queue()
        self.cancel_flag = threading.Event()
        self.running = False

    def start(self, work: Callable[[Callable[..., None], Callable[[], bool]], Any],
              on_done: Callable[[Any], None], on_error: Callable[[str], None],
              on_progress: Callable[..., None] | None = None) -> None:
        if self.running:
            return
        self.running = True
        self.cancel_flag.clear()
        self._on_done, self._on_error, self._on_progress = on_done, on_error, on_progress

        def runner():
            try:
                self.queue.put(("done", work(lambda *a: self.queue.put(("progress", a)), self.cancel_flag.is_set)))
            except Exception as exc:  # reported on the UI thread
                self.queue.put(("error", str(exc)))

        threading.Thread(target=runner, daemon=True).start()
        self.widget.after(30, self._poll)

    def cancel(self) -> None:
        self.cancel_flag.set()

    def _poll(self) -> None:
        latest = finished = None
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "progress":
                    latest = payload
                else:
                    finished = (kind, payload)
        except queue.Empty:
            pass
        if latest is not None and self._on_progress:
            self._on_progress(*latest)
        if finished is None:
            self.widget.after(30, self._poll)
            return
        self.running = False
        (self._on_done if finished[0] == "done" else self._on_error)(finished[1])
