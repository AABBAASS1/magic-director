"""RenderScheduler: at most one render task per run at a time, and no request lost.

Why: renders run as background tasks in a thread pool. Without this, a reject that
arrives while a render pass is running would start a second pass on the same run, and
two passes can submit the same shot twice (two paid jobs for one click).

How: the first request for a run runs the pass in the caller's thread (a background
task's worker thread). A request that arrives while that pass is running only leaves a
note ("run again, with this function") and returns at once. When the pass ends, the
running task checks the note: if there is one, it runs once more, so a shot rejected
mid-pass is still rendered; if not, it stops. Many requests during one pass collapse
into one rerun.

Limitation: the bookkeeping lives in this process's memory (like SpendGate's locks),
so it only coordinates one server process. Several worker processes would need a
database or queue-based lock instead.
"""

import logging
import threading
from collections.abc import Callable

logger = logging.getLogger(__name__)

RenderPass = Callable[[], None]


class RenderScheduler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: set[str] = set()
        # run_id -> the pass to run once the current one ends (the "rerun" flag).
        # The latest request wins: e.g. a finals pass asked for after a drafts pass.
        self._rerun: dict[str, RenderPass] = {}

    def request(self, run_id: str, kind: str, fn: RenderPass) -> None:
        """Run fn for run_id now, or after the pass already running for it ends."""
        with self._lock:
            if run_id in self._running:
                self._rerun[run_id] = fn
                logger.info("Render (%s) for run %s queued behind the running pass", kind, run_id)
                return
            self._running.add(run_id)

        current: RenderPass | None = fn
        try:
            while current is not None:
                current()
                with self._lock:
                    current = self._rerun.pop(run_id, None)
                    if current is None:
                        self._running.discard(run_id)  # inside the lock: no request slips by
        except BaseException:
            # A pass is expected to handle its own errors; if one escapes anyway, free the
            # run so a later click can render it, instead of blocking it forever.
            with self._lock:
                self._running.discard(run_id)
                self._rerun.pop(run_id, None)
            raise
