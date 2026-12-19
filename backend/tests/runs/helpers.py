"""Small helpers shared by the RunService test files."""

from app.forecast.forecast import Forecast
from app.runs.models import RunStatus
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


def approve_and_accept(service: RunService, run_id: str) -> Transition:
    """Approve, let the anchor render, and accept it: the run is DRAFTING with its anchor.

    For tests about drafts and later; the anchor checkpoint has its own tests.
    """
    result = approve_as_shown(service, run_id)
    service.render_drafts(run_id)  # renders only the anchor, then waits at ANCHOR_READY
    service.session.refresh(result.run)
    if result.run.status == RunStatus.ANCHOR_READY:
        service.accept_anchor(run_id)
    return result
