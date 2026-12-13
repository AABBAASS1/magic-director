"""HTTP routes for runs. Thin on purpose: each route calls one RunService method.

Long renders run as background tasks. A task never reuses the request's session
(it is closed when the response is sent); it opens its own from the app's engine.
A route schedules a render only when its call actually changed the run's state
(Transition.changed), and every render goes through the app's RenderScheduler, so a
double click never starts two renders of one run.
"""

import logging
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import Session, col, select

from app.api.schemas import (
    ApproveRun,
    CreateRun,
    PauseOut,
    PlanSettings,
    RaiseBudget,
    RunOut,
    RunSummaryOut,
    ShotOut,
)
from app.config import Settings
from app.db import get_session
from app.forecast.forecast import Forecast
from app.planning.schema import Plan
from app.runs.models import Job, JobState, Run, RunStatus, ShotRow
from app.runs.service import (
    ConfirmationRequired,
    InvalidSettings,
    InvalidState,
    RunNotFound,
    RunService,
)
from app.runs.tally import Tally, raise_options, tally

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

RenderKind = Literal["drafts", "finals"]
UNEXPECTED_ERROR = "Unexpected error during rendering; see server log."


def install_error_handlers(app: FastAPI) -> None:
    """Map the service's domain errors to HTTP statuses."""

    async def not_found(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    async def conflict(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, InvalidState)
        return JSONResponse(status_code=409, content={"detail": exc.detail})

    async def unprocessable(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    app.add_exception_handler(RunNotFound, not_found)
    app.add_exception_handler(InvalidState, conflict)
    app.add_exception_handler(ConfirmationRequired, unprocessable)
    app.add_exception_handler(InvalidSettings, unprocessable)


def build_service(app: FastAPI, session: Session) -> RunService:
    """One RunService per session, sharing the app's planner, catalog and SpendGate."""
    state = app.state
    return RunService(
        session, state.planner, state.catalog, state.gate, state.settings,
        poll_interval=state.settings.poll_interval,
    )


def get_service(request: Request, session: Session = Depends(get_session)) -> RunService:
    return build_service(request.app, session)


def _schedule_render(app: FastAPI, run_id: str, kind: RenderKind) -> None:
    """The background task: hand the render to the scheduler (one task per run)."""
    app.state.scheduler.request(run_id, kind, lambda: _render_pass(app, run_id, kind))


def _render_pass(app: FastAPI, run_id: str, kind: RenderKind) -> None:
    """One render_drafts / render_finals pass in a fresh session (the request's is closed).

    Nobody is waiting on a background task to report an error, so an unexpected one is
    logged in full and the run is marked FAILED; otherwise the UI would poll forever.
    """
    try:
        with Session(app.state.engine) as session:
            service = build_service(app, session)
            if kind == "drafts":
                service.render_drafts(run_id)
            else:
                service.render_finals(run_id)
    except Exception:
        logger.exception("Unexpected error during %s rendering for run %s", kind, run_id)
        _mark_failed(app, run_id)


def _mark_failed(app: FastAPI, run_id: str) -> None:
    """Fresh session: the failed pass's session may be mid-transaction or broken."""
    with Session(app.state.engine) as session:
        run = session.get(Run, run_id)
        if run is None:
            return
        run.status = RunStatus.FAILED
        run.pause_reason = UNEXPECTED_ERROR
        session.commit()


# ---- response building ----------------------------------------------------------


def _media_url(settings: Settings, video_path: str | None) -> str | None:
    """media_dir/<run>/<job>.mp4 -> /api/media/<run>/<job>.mp4 (the static mount).

    A file outside media_dir can't be served by the mount, so it gets no URL (None)
    rather than failing the whole response.
    """
    if video_path is None:
        return None
    path = Path(video_path)
    if not path.is_relative_to(settings.media_dir):
        logger.warning("Video %s is outside media_dir; not linking it", video_path)
        return None
    return f"/api/media/{path.relative_to(settings.media_dir).as_posix()}"


def _job_url(session: Session, settings: Settings, job_id: str | None) -> str | None:
    job = session.get(Job, job_id) if job_id else None
    return _media_url(settings, job.video_path) if job else None


def _charges_by_shot(session: Session, run_id: str) -> dict[str, list[int]]:
    """Real charges per shot, in render order, counted the way the ledger counts spent
    (succeeded jobs only)."""
    jobs = session.exec(
        select(Job)
        .where(Job.run_id == run_id, Job.state == JobState.SUCCEEDED)
        .order_by(col(Job.created_at))
    ).all()
    charges: dict[str, list[int]] = {}
    for job in jobs:
        charges.setdefault(job.shot_id, []).append(job.charged or 0)
    return charges


def _spent_formula(charges: list[int]) -> str:
    """Group equal charges: [192, 192, 720] -> "2 × 192 + 1 × 720 = 1,104"; [] -> "0".

    Grouped by the amount really charged (not the quote), so the line always adds up to
    the shot's spent, even if a provider charged a different price for one render.
    """
    if not charges:
        return "0"
    counts: dict[int, int] = {}
    for amount in charges:  # dicts keep first-seen order: drafts before the final
        counts[amount] = counts.get(amount, 0) + 1
    terms = " + ".join(f"{count} × {amount:,}" for amount, count in counts.items())
    return f"{terms} = {sum(charges):,}"


def _pause_out(run: Run, run_tally: Tally | None) -> PauseOut | None:
    """Why the run paused and, for a shortfall, the two budgets it can be raised to."""
    if run.status != RunStatus.PAUSED_BUDGET:
        return None
    stage: Literal["drafts", "full_quality"] = (
        "full_quality" if run.paused_from == RunStatus.FINALIZING.value else "drafts"
    )
    options = (
        raise_options(run_tally, run.pause_needed)
        if run.pause_needed is not None and run_tally is not None and run.overrun == 0
        else None
    )
    return PauseOut(
        needed=run.pause_needed,
        reason=run.pause_reason or "",
        stage=stage,
        to_finish=options.to_finish if options else None,
        cover_next_budget=options.cover_next_budget if options else None,
        cover_rest_budget=options.cover_rest_budget if options else None,
    )


def to_run_out(service: RunService, run: Run) -> RunOut:
    session, settings = service.session, service.settings
    session.refresh(run)
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
    reasons = (
        {shot.index: shot.model_reason for shot in Plan.model_validate_json(run.plan_json).shots}
        if run.plan_json
        else {}
    )
    charges = _charges_by_shot(session, run.id)
    shots = [
        ShotOut(
            id=row.id, index=row.index, description=row.description, prompt=row.prompt,
            model=row.model, model_reason=reasons.get(row.index, ""), seconds=row.seconds,
            status=row.status.value, policy=row.policy, policy_reason=row.policy_reason,
            draft_attempts=row.draft_attempts,
            draft_url=_job_url(session, settings, row.draft_job_id),
            final_url=_job_url(session, settings, row.final_job_id),
            spent=sum(charges.get(row.id, [])),
            spent_formula=_spent_formula(charges.get(row.id, [])),
        )
        for row in sorted(rows, key=lambda row: row.index)
    ]
    run_tally = tally(session, run, service.gate) if run.forecast_json is not None else None
    return RunOut(
        id=run.id,
        status=run.status.value,
        idea=run.idea,
        coming_soon_suggestion=run.coming_soon_suggestion,
        budget=run.budget,
        final_resolution=run.final_resolution,
        forecast=Forecast.model_validate_json(run.forecast_json) if run.forecast_json else None,
        tally=run_tally,
        shots=shots,
        pause=_pause_out(run, run_tally),
        video_url=f"/api/runs/{run.id}/video" if run.status == RunStatus.FINAL_READY else None,
        demo_mode=settings.demo_mode,
    )


# ---- routes ---------------------------------------------------------------------


@router.post("/runs", status_code=201)
def create_run(body: CreateRun, service: RunService = Depends(get_service)) -> RunOut:
    return to_run_out(service, service.create_run(body.idea, body.preset))


@router.get("/runs")
def list_runs(
    limit: int = Query(default=10, ge=1, le=50),
    service: RunService = Depends(get_service),
) -> list[RunSummaryOut]:
    """Recent runs, newest first, so a user can get back to a run they left."""
    return [
        RunSummaryOut(
            id=s.id, idea=s.idea, status=s.status, budget=s.budget, spent=s.spent,
            created_at=s.created_at,
        )
        for s in service.recent_runs(limit)
    ]


@router.get("/runs/{run_id}")
def get_run(run_id: str, service: RunService = Depends(get_service)) -> RunOut:
    return to_run_out(service, service.get_run(run_id))


@router.patch("/runs/{run_id}/plan")
def update_plan(
    run_id: str, body: PlanSettings, service: RunService = Depends(get_service)
) -> RunOut:
    run = service.update_plan_settings(run_id, body.budget, body.final_resolution)
    return to_run_out(service, run)


@router.post("/runs/{run_id}/approve", status_code=202)
def approve(
    run_id: str,
    body: ApproveRun,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    result = service.approve(run_id, budget=body.budget, forecast_total=body.forecast_total)
    # Only the call that moved PLANNED -> DRAFTING starts renders; a double click does not.
    if result.changed:
        background.add_task(_schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, result.run)


@router.post("/runs/{run_id}/shots/{shot_id}/approve")
def approve_shot(
    run_id: str, shot_id: str, service: RunService = Depends(get_service)
) -> RunOut:
    return to_run_out(service, service.approve_shot(run_id, shot_id))


@router.post("/runs/{run_id}/shots/{shot_id}/reject", status_code=202)
def reject_shot(
    run_id: str,
    shot_id: str,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    run = service.reject_shot(run_id, shot_id)
    # A second reject of the same shot is refused (409) by the service. Each accepted
    # reject asks for a pass; the scheduler folds requests made mid-pass into one rerun.
    background.add_task(_schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, run)


@router.post("/runs/{run_id}/budget")
def raise_budget(
    run_id: str,
    body: RaiseBudget,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    result = service.raise_budget(run_id, body.budget, body.confirm)
    run = result.run
    # Only the call that resumed a paused run restarts its interrupted render.
    if result.changed and run.status == RunStatus.DRAFTING:
        background.add_task(_schedule_render, request.app, run_id, "drafts")
    elif result.changed and run.status == RunStatus.FINALIZING:
        background.add_task(_schedule_render, request.app, run_id, "finals")
    return to_run_out(service, run)


@router.post("/runs/{run_id}/finalize", status_code=202)
def finalize(
    run_id: str,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    result = service.finalize(run_id)
    if result.changed:
        background.add_task(_schedule_render, request.app, run_id, "finals")
    return to_run_out(service, result.run)


@router.get("/runs/{run_id}/video")
def download_video(run_id: str, service: RunService = Depends(get_service)) -> FileResponse:
    run = service.get_run(run_id)
    if run.status != RunStatus.FINAL_READY or run.video_path is None:
        raise InvalidState(f"The video is ready only when the run is FINAL_READY; it is {run.status.value}")
    if not Path(run.video_path).is_file():
        raise InvalidState("The final video is missing on the server; it may have been deleted.")
    return FileResponse(
        run.video_path,
        media_type="video/mp4",
        filename=f"imagine-engine-{run.id[:8]}.mp4",
    )

