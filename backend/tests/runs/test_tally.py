"""Tally: predicted / spent / reserved / remaining and itemized savings, each with its formula."""

from sqlmodel import Session, select

from app.runs.models import RunStatus, ShotRow, ShotStatus
from app.runs.service import RunService
from app.runs.tally import Tally, raise_options, tally
from tests.runs.helpers import approve_and_accept

IDEA = "A 30-second ad for a reusable water bottle"


def test_tally_before_spend_is_the_forecast_estimate(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)

    result = tally(session, run, service.gate)

    assert (result.predicted, result.spent, result.reserved, result.remaining) == (
        1877, 0, 0, 2500)
    assert (result.baseline, result.saved, result.basis) == (1949, 72, "estimate")
    assert [line.basis for line in result.savings] == ["estimate"]
    assert (result.reroll_rate, result.reroll_source, result.overrun) == (0.5, "assumption", 0)


def test_tally_formula_strings(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    assert tally(session, run, service.gate).baseline_formula == (
        "baseline = sum of full-quality cost × (1 + 0.50) + anchor image 5 = 1,949")

    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    shots = sorted(session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all(),
                   key=lambda shot: shot.index)
    service.reject_shot(run.id, shots[1].id)
    service.render_drafts(run.id)
    for shot in shots:
        session.refresh(shot)
        if shot.status == ShotStatus.DRAFT_READY:
            service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    service.render_finals(run.id)

    result = tally(session, run, service.gate)
    assert result.basis == "actual"
    assert [line.formula for line in result.savings] == [
        "drafts caught = sum of (re-rolls × (full − draft)) − sum of draft, "
        "over drafted shots = 528 − 192 = 336"
    ]
    assert result.saved == 336
    assert result.spent == 5 + 1488 + 192
    assert result.remaining == 2500 - 1685


# ---- fix round 1 (critique F1, F3): actual baseline and what is left to spend --------


def _finished_tally(service: RunService, session: Session, rejects: int) -> Tally:
    """Approve and render a fake run; reject the drafted shot (shot 2) `rejects` times."""
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    shots = sorted(session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all(),
                   key=lambda shot: shot.index)
    for _ in range(rejects):
        service.reject_shot(run.id, shots[1].id)
        service.render_drafts(run.id)
    for shot in shots:
        session.refresh(shot)
        if shot.status == ShotStatus.DRAFT_READY:
            service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    service.render_finals(run.id)
    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    return tally(session, run, service.gate)


def test_actual_baseline_without_rerolls(service: RunService, session: Session) -> None:
    result = _finished_tally(service, session, rejects=0)

    assert (result.baseline_actual, result.spent, result.saved) == (1301, 1493, -192)
    assert result.baseline_actual - result.spent == result.saved
    assert result.baseline_actual_formula == (
        "baseline (actual) = sum of (full-quality cost × review renders) "
        "= 288 × 1 + 720 × 1 + 288 × 1 + anchor image 5 = 1,301"
    )
    # The estimate baseline stays, as the secondary line.
    assert result.baseline == 1949


def test_actual_baseline_after_one_reroll(service: RunService, session: Session) -> None:
    result = _finished_tally(service, session, rejects=1)

    assert (result.baseline_actual, result.spent, result.saved) == (2021, 1685, 336)
    assert result.baseline_actual - result.spent == result.saved
    assert result.baseline_actual_formula == (
        "baseline (actual) = sum of (full-quality cost × review renders) "
        "= 288 × 1 + 720 × 2 + 288 × 1 + anchor image 5 = 2,021"
    )


def test_estimate_tally_has_no_actual_baseline(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    result = tally(session, run, service.gate)
    assert (result.baseline_actual, result.baseline_actual_formula) == (None, None)


def test_open_run_has_forecast_left_to_spend(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    result = tally(session, run, service.gate)
    assert (result.forecast_left, result.closed) == (1877, False)

    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    result = tally(session, run, service.gate)
    # 5 for the anchor image and 288 + 192 + 288 of review renders are spent; the rest of
    # the forecast is still to come.
    assert (result.spent, result.forecast_left, result.closed) == (773, 1877 - 773, False)


def test_finished_run_has_nothing_left_to_spend(service: RunService, session: Session) -> None:
    result = _finished_tally(service, session, rejects=0)
    # 1,493 of a 1,877 forecast was spent; the other 384 will never be spent.
    assert (result.forecast_left, result.closed) == (0, True)


def test_failed_run_has_nothing_left_to_spend(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    run.status = RunStatus.FAILED
    session.commit()
    result = tally(session, run, service.gate)
    assert (result.forecast_left, result.closed) == (0, True)


def test_raise_options_cover_at_least_the_next_render() -> None:
    """Once re-rolls outrun the forecast, "the rest" is at least the next render."""
    base = Tally(predicted=1872, spent=1800, reserved=0, remaining=12, baseline=1944,
                 baseline_formula="", savings=[], saved=0, basis="estimate", reroll_rate=0.5,
                 reroll_source="assumption", overrun=0, forecast_left=72, closed=False)
    options = raise_options(base, needed=720)
    assert (options.to_finish, options.cover_next_budget, options.cover_rest_budget) == (
        720, 2520, 2520)
