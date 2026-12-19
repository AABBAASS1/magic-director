"""Budget and status writes are compare-and-set: a request acting on numbers it read
earlier can never overwrite a change another request made in the meantime.

Each race is forced deterministically: a hook runs the competing request at the exact
point between this request's read and its write.
"""

import threading
import time
from contextlib import suppress
from typing import Any

import pytest
from sqlmodel import Session, select

from app.forecast.forecast import Forecast
from app.runs import service as service_module
from app.runs.models import BudgetChange, Job, Run, RunStatus, ShotRow, ShotStatus
from app.runs.service import InvalidSettings, InvalidState, RunService
from tests.runs.helpers import approve_and_accept, approve_as_shown

IDEA = "A 30-second ad for a reusable water bottle"


def second_service(service: RunService) -> RunService:
    """A RunService on its own session, like a second overlapping HTTP request."""
    other = Session(service.session.get_bind())
    return RunService(other, service.planner, service.catalog, service.gate, service.settings)


def forecast_total(run: Run) -> int:
    assert run.forecast_json is not None
    return Forecast.model_validate_json(run.forecast_json).total


def shots_of(session: Session, run_id: str) -> list[ShotRow]:
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
    return sorted(rows, key=lambda shot: shot.index)


# ---- approve carries the numbers the user saw ----------------------------------------


def test_approve_with_the_shown_numbers_starts_the_run(service: RunService) -> None:
    run = service.create_run(IDEA, None)

    result = service.approve(run.id, budget=2500, forecast_total=1877)

    assert result.changed is True
    assert result.run.status == RunStatus.DRAFTING


@pytest.mark.parametrize(("budget", "total"), [(2400, 1877), (2500, 1949)])
def test_approve_with_numbers_the_run_no_longer_has_is_409(
    service: RunService, session: Session, budget: int, total: int
) -> None:
    run = service.create_run(IDEA, None)

    with pytest.raises(InvalidState, match="changed"):
        service.approve(run.id, budget=budget, forecast_total=total)

    session.refresh(run)
    assert run.status == RunStatus.PLANNED
    assert run.approved_at is None
    assert session.exec(select(Job)).all() == []


def test_plan_edit_between_approve_read_and_write_blocks_the_approve(
    service: RunService, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = service.create_run(IDEA, None)
    other = second_service(service)
    original = RunService._transition

    def edit_first(self: RunService, run_id: str, *args: Any, **kwargs: Any) -> bool:
        # The approve has read budget 2,500; the user's edit lands before it writes.
        other.update_plan_settings(run_id, budget=3000, final_resolution=None)
        monkeypatch.setattr(RunService, "_transition", original)
        return original(self, run_id, *args, **kwargs)

    monkeypatch.setattr(RunService, "_transition", edit_first)

    with pytest.raises(InvalidState, match="changed"):
        service.approve(run.id, budget=2500, forecast_total=1877)

    session.refresh(run)
    assert (run.status, run.budget, run.approved_at) == (RunStatus.PLANNED, 3000, None)
    other.session.close()


def test_approve_between_plan_edit_read_and_write_makes_the_edit_409(
    service: RunService, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = service.create_run(IDEA, None)
    other = second_service(service)
    real_forecast = service_module.forecast

    def approve_meanwhile(*args: Any, **kwargs: Any) -> Forecast:
        # The edit has checked the run is PLANNED; the approve lands before it writes.
        approve_as_shown(other, run.id)
        monkeypatch.setattr(service_module, "forecast", real_forecast)
        return real_forecast(*args, **kwargs)

    monkeypatch.setattr(service_module, "forecast", approve_meanwhile)

    with pytest.raises(InvalidState, match="PLANNED"):
        service.update_plan_settings(run.id, budget=3000, final_resolution="720p")

    session.refresh(run)
    assert (run.status, run.budget, run.final_resolution) == (
        RunStatus.DRAFTING, 2500, "1080p")
    assert session.exec(select(BudgetChange)).all() == []
    other.session.close()


# ---- raise_budget under the gate's lock ------------------------------------------------


def test_two_concurrent_raises_never_lower_the_budget(
    service: RunService, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    run_id = run.id
    both_read = threading.Barrier(2, timeout=0.5)
    real_ledger_for = service.gate.ledger_for
    names = threading.local()

    def ledger_after_both_read(db: Session, target: Run) -> Any:
        ledger = real_ledger_for(db, target)
        # Only both threads get here if the read is not locked; else it times out.
        with suppress(threading.BrokenBarrierError):
            both_read.wait()
        if getattr(names, "budget", None) == 2800:
            time.sleep(0.2)  # the smaller raise writes last
        return ledger

    monkeypatch.setattr(service.gate, "ledger_for", ledger_after_both_read)
    errors: list[Exception] = []

    def raise_to(budget: int) -> None:
        names.budget = budget
        mine = second_service(service)
        try:
            mine.raise_budget(run_id, budget, confirm=True)
        except (InvalidSettings, InvalidState) as error:
            errors.append(error)
        finally:
            mine.session.close()

    threads = [threading.Thread(target=raise_to, args=(b,)) for b in (3000, 2800)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    session.refresh(run)
    assert run.budget == 3000
    changes = session.exec(select(BudgetChange).order_by(BudgetChange.created_at)).all()  # type: ignore[arg-type]
    # Every logged change starts from the budget the previous one ended at.
    previous = 2500
    for change in changes:
        assert change.old_budget == previous
        assert change.new_budget > change.old_budget
        previous = change.new_budget
    assert previous == 3000


# ---- reject racing finalize ------------------------------------------------------------


def test_reject_racing_finalize_is_409_and_no_rejected_shot_gets_a_final(
    service: RunService, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    shots = shots_of(session, run.id)
    for shot in shots[:2]:
        service.approve_shot(run.id, shot.id)
    last = shots[2]
    other = second_service(service)
    original = RunService._get_shot

    def approve_and_finalize_meanwhile(self: RunService, target: Run, shot_id: str) -> ShotRow:
        shot = original(self, target, shot_id)
        # The reject has read the shot as DRAFT_READY; another tab approves it and
        # renders full quality before the reject writes.
        monkeypatch.setattr(RunService, "_get_shot", original)
        other.approve_shot(target.id, shot_id)
        other.finalize(target.id)
        return shot

    monkeypatch.setattr(RunService, "_get_shot", approve_and_finalize_meanwhile)

    with pytest.raises(InvalidState):
        service.reject_shot(run.id, last.id)

    session.refresh(run)
    session.refresh(last)
    assert run.status == RunStatus.FINALIZING
    assert last.status == ShotStatus.APPROVED
    other.render_finals(run.id)
    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    assert ShotStatus.REJECTED not in {shot.status for shot in shots_of(session, run.id)}
    other.session.close()
