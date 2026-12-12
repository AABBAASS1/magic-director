from sqlmodel import Session

from app.forecast.forecast import reroll_rate_source
from app.runs.models import Run, RunStatus, ShotRow, ShotStatus


def _finished_runs(session: Session, count: int, shots_each: int, extra_attempts: int) -> None:
    """Add `count` FINAL_READY runs; the first shot of the first runs absorbs the extra attempts."""
    for i in range(count):
        run = Run(idea=f"idea {i}", status=RunStatus.FINAL_READY, budget=2500,
                  final_resolution="1080p", reroll_rate=0.5, reroll_source="assumption")
        session.add(run)
        session.commit()
        for s in range(shots_each):
            extra = 1 if (i < extra_attempts and s == 0) else 0
            session.add(ShotRow(run_id=run.id, index=s, description="d", prompt="p",
                                model="ltx-2.5", seconds=4, status=ShotStatus.FINAL_READY,
                                draft_attempts=1 + extra))
    session.commit()


def test_reroll_source_assumption_below_min_runs(session: Session) -> None:
    _finished_runs(session, 9, 4, 8)
    assert reroll_rate_source(session, 0.5, 10) == (0.5, "assumption")


def test_reroll_source_observed_at_min_runs(session: Session) -> None:
    _finished_runs(session, 10, 4, 8)
    assert reroll_rate_source(session, 0.5, 10) == (0.2, "observed (10 runs)")


def test_unfinished_runs_are_ignored(session: Session) -> None:
    session.add(Run(idea="x", status=RunStatus.DRAFTS_READY, budget=1, final_resolution="1080p",
                    reroll_rate=0.5, reroll_source="assumption"))
    session.commit()
    assert reroll_rate_source(session, 0.5, 1) == (0.5, "assumption")


def test_finished_runs_without_shots_fall_back(session: Session) -> None:
    _finished_runs(session, 2, 0, 0)
    assert reroll_rate_source(session, 0.5, 1) == (0.5, "assumption")
