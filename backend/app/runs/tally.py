"""The run's tally panel: credits predicted, spent, reserved, remaining and saved.

Spend figures come from the SpendGate's ledger (rebuilt from Job rows), so the panel
can never disagree with the cap that is actually enforced. Savings come from the
forecast before the run ("estimate") and from real draft attempts after it ("actual").
"""

from typing import Literal

from pydantic import BaseModel
from sqlmodel import Session, select

from app.forecast.forecast import Forecast, SavingsLine, drafts_caught
from app.runs.models import Run, RunStatus, ShotRow
from app.spend.gate import SpendGate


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


def tally(session: Session, run: Run, gate: SpendGate) -> Tally:
    """Build the tally for one run. A coming-soon run has no forecast, so it shows zeros."""
    ledger = gate.ledger_for(session, run)
    stored = Forecast.model_validate_json(run.forecast_json) if run.forecast_json else None
    predicted = stored.total if stored else 0
    baseline = stored.baseline if stored else 0

    savings: list[SavingsLine] = []
    basis: Literal["estimate", "actual"] = "estimate"
    if stored is not None and run.status == RunStatus.FINAL_READY:
        basis = "actual"
        savings = [_actual_drafts_caught(session, run, stored)]
    elif stored is not None:
        savings = list(stored.savings)

    rate = run.reroll_rate
    return Tally(
        predicted=predicted,
        spent=ledger.spent,
        reserved=ledger.reserved_total,
        remaining=ledger.available,
        baseline=baseline,
        baseline_formula=f"baseline = Σ full-quality cost × (1 + {rate:.2f}) = {baseline:,}",
        savings=savings,
        saved=sum(line.credits for line in savings),
        basis=basis,
        reroll_rate=rate,
        reroll_source=run.reroll_source,
        overrun=run.overrun,
    )


def _actual_drafts_caught(session: Session, run: Run, stored: Forecast) -> SavingsLine:
    """Drafts caught from what really happened: each drafted shot's real attempt count.

    Prices come from the stored forecast (the prices the user approved), attempts from
    the shot rows. Direct shots are passed too, though the actual formula ignores them.
    """
    shots = session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
    attempts_by_index = {shot.index: shot.draft_attempts for shot in shots}
    drafted: list[tuple[int, int, int]] = []
    direct_full: list[int] = []
    for shot_forecast in stored.shots:
        if shot_forecast.policy == "draft":
            attempts = attempts_by_index[shot_forecast.index]
            drafted.append((shot_forecast.draft, shot_forecast.final, attempts))
        else:
            direct_full.append(shot_forecast.final)
    return drafts_caught(drafted, direct_full, None)
