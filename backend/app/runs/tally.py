"""The run's tally panel: credits predicted, spent, reserved, remaining and saved.

Spend figures come from the SpendGate's ledger (rebuilt from Job rows), so the panel
can never disagree with the cap that is actually enforced. Savings come from the
forecast before the run ("estimate") and from real draft attempts after it ("actual").

After the run there are two baselines. The estimate one (what the forecast said plain
full-quality rendering would cost) stays for comparison. The actual one prices what
really happened as if there had been no drafts, so `baseline_actual − spent = saved`
is one subtraction anyone can check.
"""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel
from sqlmodel import Session, col, select

from app.forecast.forecast import Forecast, SavingsLine, drafts_caught
from app.job_kind import IMAGE_KINDS, JobKind
from app.runs.models import Job, JobState, Run, RunStatus, ShotRow
from app.spend.gate import SpendGate

# Nothing more is ever spent on a run in these states.
CLOSED_STATUSES = (RunStatus.FINAL_READY, RunStatus.FAILED)


class Tally(BaseModel):
    predicted: int
    spent: int
    reserved: int
    remaining: int
    baseline: int
    baseline_formula: str
    savings: list[SavingsLine]
    saved: int
    basis: Literal["estimate", "actual"]
    reroll_rate: float
    reroll_source: str
    overrun: int
    # Forecast credits not yet spent or reserved; 0 once the run is closed, because
    # what was not spent by then never will be.
    forecast_left: int
    # FINAL_READY or FAILED: the forecast is history ("at approval"), not a plan.
    closed: bool
    # Set only on the actual basis: the same outcome priced without drafts.
    baseline_actual: int | None = None
    baseline_actual_formula: str | None = None


def tally(session: Session, run: Run, gate: SpendGate) -> Tally:
    """Build the tally for one run. A coming-soon run has no forecast, so it shows zeros."""
    ledger = gate.ledger_for(session, run)
    stored = Forecast.model_validate_json(run.forecast_json) if run.forecast_json else None
    predicted = stored.total if stored else 0
    baseline = stored.baseline if stored else 0

    savings: list[SavingsLine] = []
    basis: Literal["estimate", "actual"] = "estimate"
    baseline_actual: tuple[int, str] | None = None
    if stored is not None and run.status == RunStatus.FINAL_READY:
        basis = "actual"
        attempts = _attempts_by_index(session, run)
        savings = [_actual_drafts_caught(stored, attempts)]
        baseline_actual = _actual_baseline(
            stored, attempts, _spent_on(session, run, IMAGE_KINDS),
            _spent_on(session, run, (JobKind.REMAKE,)),
        )
    elif stored is not None:
        savings = list(stored.savings)

    closed = run.status in CLOSED_STATUSES
    forecast_left = 0 if closed else max(0, predicted - ledger.spent - ledger.reserved_total)
    rate = run.reroll_rate
    return Tally(
        predicted=predicted,
        spent=ledger.spent,
        reserved=ledger.reserved_total,
        remaining=ledger.available,
        baseline=baseline,
        baseline_formula=_baseline_formula(
            rate, baseline, stored.anchor + stored.stills if stored else 0,
            _pictures_label(stored)),
        savings=savings,
        saved=sum(line.credits for line in savings),
        basis=basis,
        reroll_rate=rate,
        reroll_source=run.reroll_source,
        overrun=run.overrun,
        forecast_left=forecast_left,
        closed=closed,
        baseline_actual=baseline_actual[0] if baseline_actual else None,
        baseline_actual_formula=baseline_actual[1] if baseline_actual else None,
    )


def _pictures_label(stored: Forecast | None) -> str:
    several = stored is not None and (stored.takes > 1 or stored.stills > 0)
    return "pictures" if several else "anchor image"


def _baseline_formula(rate: float, baseline: int, pictures: int, label: str) -> str:
    term = f" + {label} {pictures:,}" if pictures else ""
    return f"baseline = sum of full-quality cost × (1 + {rate:.2f}){term} = {baseline:,}"


def _spent_on(session: Session, run: Run, kinds: Sequence[JobKind]) -> int:
    """Credits really charged for these kinds of job."""
    jobs = session.exec(
        select(Job).where(
            Job.run_id == run.id, col(Job.kind).in_(kinds), Job.state == JobState.SUCCEEDED
        )
    ).all()
    return sum(job.charged or 0 for job in jobs)


def _attempts_by_index(session: Session, run: Run) -> dict[int, int]:
    """Review renders per shot index: drafts for a drafted shot, full renders otherwise."""
    shots = session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
    return {shot.index: shot.draft_attempts for shot in shots}


def _actual_drafts_caught(stored: Forecast, attempts: dict[int, int]) -> SavingsLine:
    """Drafts caught from what really happened: each drafted shot's real attempt count.

    Prices come from the stored forecast (the prices the user approved), attempts from
    the shot rows. Direct shots are passed too, though the actual formula ignores them.
    """
    drafted: list[tuple[int, int, int]] = []
    direct_full: list[int] = []
    for shot_forecast in stored.shots:
        if shot_forecast.policy == "draft":
            drafted.append((shot_forecast.draft, shot_forecast.final, attempts[shot_forecast.index]))
        else:
            direct_full.append(shot_forecast.final)
    return drafts_caught(drafted, direct_full, None)


def _actual_baseline(
    stored: Forecast, attempts: dict[int, int], pictures_spent: int, changes_spent: int
) -> tuple[int, str]:
    """What this run's outcome would have cost with no drafts: sum of full price × review renders.

    A drafted shot's every draft attempt would have been a full-quality render instead
    (the re-rolls happen either way, just at full price). A direct shot's review renders
    already were full quality. So for a drafted shot, baseline − spent is
    a·f − (a·d + f) = (a − 1)(f − d) − d: exactly its "drafts caught" actual line, and
    baseline_actual − spent equals the drafts-only saving.
    """
    terms = [(shot.final, attempts[shot.index]) for shot in stored.shots]
    # The pictures were bought either way, so they sit in the baseline as they really cost.
    # So were the changes the user asked for once the video was finished.
    total = sum(full * count for full, count in terms) + pictures_spent + changes_spent
    spelled = " + ".join(f"{full:,} × {count}" for full, count in terms)
    if pictures_spent:
        spelled += f" + {_pictures_label(stored)} {pictures_spent:,}"
    if changes_spent:
        spelled += f" + changes {changes_spent:,}"
    formula = (
        f"baseline (actual) = sum of (full-quality cost × review renders) = {spelled} = {total:,}"
    )
    return total, formula


class RaiseOptions(BaseModel):
    """The two budgets a paused run offers (critique F2), worked out here, not in the UI.

    to_finish: credits still needed to finish the plan from now, which is the forecast
    not yet spent or reserved. It is at least `needed`: once re-rolls have outrun the
    forecast, the next render alone is what is known to be still to come.
    """

    to_finish: int
    cover_next_budget: int  # spent + reserved + the next render: may pause again
    cover_rest_budget: int  # spent + reserved + to_finish: the plan as forecast


def raise_options(current: Tally, needed: int) -> RaiseOptions:
    committed = current.spent + current.reserved
    to_finish = max(needed, current.predicted - committed)
    return RaiseOptions(
        to_finish=to_finish,
        cover_next_budget=committed + needed,
        cover_rest_budget=committed + to_finish,
    )
