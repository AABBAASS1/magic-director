"""RenderScheduler: at most one render task per run, and no request is ever lost."""

import threading
import time

import pytest

from app.runs.scheduler import RenderScheduler


class SlowRender:
    """A render pass that takes a while and records whether two passes ever overlap."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.calls = 0
        self.active = 0
        self.max_active = 0
        self.started = threading.Event()
        self._lock = threading.Lock()

    def __call__(self) -> None:
        with self._lock:
            self.calls += 1
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        self.started.set()
        time.sleep(self.seconds)
        with self._lock:
            self.active -= 1


def test_requests_during_a_render_run_it_once_more_never_concurrently() -> None:
    scheduler = RenderScheduler()
    render = SlowRender(seconds=0.2)
    first = threading.Thread(target=scheduler.request, args=("run-1", "drafts", render))
    first.start()
    assert render.started.wait(timeout=5)

    # Three clicks while the first pass is still rendering: each returns at once.
    others = [
        threading.Thread(target=scheduler.request, args=("run-1", "drafts", render))
        for _ in range(3)
    ]
    for thread in others:
        thread.start()
    for thread in others:
        thread.join(timeout=5)
        assert not thread.is_alive()
    first.join(timeout=5)

    assert render.calls == 2  # the first pass plus one rerun that covers all three clicks
    assert render.max_active == 1


def test_a_request_after_the_task_finished_starts_a_new_one() -> None:
    scheduler = RenderScheduler()
    render = SlowRender(seconds=0)

    scheduler.request("run-1", "drafts", render)
    scheduler.request("run-1", "drafts", render)

    assert render.calls == 2


def test_different_runs_render_independently() -> None:
    scheduler = RenderScheduler()
    first, second = SlowRender(seconds=0.2), SlowRender(seconds=0)
    thread = threading.Thread(target=scheduler.request, args=("run-1", "drafts", first))
    thread.start()
    assert first.started.wait(timeout=5)

    scheduler.request("run-2", "drafts", second)  # not blocked by run-1's task

    assert second.calls == 1
    thread.join(timeout=5)


def test_the_rerun_uses_the_latest_requested_pass() -> None:
    scheduler = RenderScheduler()
    drafts = SlowRender(seconds=0.2)
    finals = SlowRender(seconds=0)
    thread = threading.Thread(target=scheduler.request, args=("run-1", "drafts", drafts))
    thread.start()
    assert drafts.started.wait(timeout=5)

    scheduler.request("run-1", "finals", finals)
    thread.join(timeout=5)

    assert (drafts.calls, finals.calls) == (1, 1)


def test_a_pass_that_raises_does_not_block_the_run_forever() -> None:
    scheduler = RenderScheduler()

    def broken() -> None:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        scheduler.request("run-1", "drafts", broken)
    render = SlowRender(seconds=0)
    scheduler.request("run-1", "drafts", render)

    assert render.calls == 1
