"""The percentage: finished steps plus an honest guess about the current one."""

from hypothesis import given
from hypothesis import strategies as st

from app.progress import percent, share_done, usual


def test_starts_at_zero_and_ends_only_when_everything_is_finished() -> None:
    assert percent([3, 8, 12], 0, 0) == 0
    assert percent([3, 8, 12], 3, 0) == 100


def test_finished_steps_count_by_how_long_they_take() -> None:
    assert percent([10, 30], 1, 0) == 25


def test_a_step_that_runs_far_too_long_never_looks_finished() -> None:
    assert percent([10, 10], 0, 10_000) <= 50
    assert percent([10, 10], 1, 10_000) == 99


@given(st.floats(0, 1e4), st.floats(0, 1e4), st.integers(0, 3))
def test_never_goes_backwards(first: float, second: float, done: int) -> None:
    steps = [5.0, 20.0, 5.0, 60.0]
    early, late = sorted((first, second))
    assert percent(steps, done, early) <= percent(steps, done, late)
    assert percent(steps, done, late) <= percent(steps, done + 1, 0)
    assert 0 <= share_done(early, 5) <= 1


def test_usual_is_the_middle_one_so_an_odd_run_does_not_skew_it() -> None:
    assert usual([10, 11, 400], guess=5) == 11
    assert usual([], guess=5) == 5
