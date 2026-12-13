"""Small helpers shared by the RunService test files."""

from app.forecast.forecast import Forecast
from app.runs.service import RunService, Transition


def approve_as_shown(service: RunService, run_id: str) -> Transition:
    """Approve with the budget and forecast total the Plan screen would show right now.

    The real UI sends the numbers it displayed; a test that just wants the run approved
    sends the current ones.
    """
    run = service.get_run(run_id)
    service.session.refresh(run)
    total = Forecast.model_validate_json(run.forecast_json).total if run.forecast_json else 0
    return service.approve(run_id, budget=run.budget, forecast_total=total)
