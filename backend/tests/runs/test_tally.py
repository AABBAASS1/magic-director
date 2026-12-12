"""Tally: predicted / spent / reserved / remaining and itemized savings, each with its formula."""

from sqlmodel import Session, select

from app.runs.models import ShotRow, ShotStatus
from app.runs.service import RunService
from app.runs.tally import tally

IDEA = "A 30-second ad for a reusable water bottle"


def test_tally_before_spend_is_the_forecast_estimate(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)

    result = tally(session, run, service.gate)

    assert (result.predicted, result.spent, result.reserved, result.remaining) == (
        1872, 0, 0, 2500)
    assert (result.baseline, result.saved, result.basis) == (1944, 72, "estimate")
    assert [line.basis for line in result.savings] == ["estimate"]
    assert (result.reroll_rate, result.reroll_source, result.overrun) == (0.5, "assumption", 0)


def test_tally_formula_strings(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    assert tally(session, run, service.gate).baseline_formula == (
        "baseline = Σ full-quality cost × (1 + 0.50) = 1,944")

    service.approve(run.id)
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
        "drafts caught = Σ re-rolls × (full − draft) − Σ draft, over drafted shots = 528 − 192 = 336"
    ]
    assert result.saved == 336
    assert result.spent == 1488 + 192
    assert result.remaining == 2500 - 1680
