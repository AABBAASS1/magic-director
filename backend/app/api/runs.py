"""HTTP routes for runs. Thin on purpose: each route calls one RunService method.

Long renders run as background tasks. A task never reuses the request's session
(it is closed when the response is sent); it opens its own from the app's engine.
"""

from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import Session, select

from app.api.schemas import CreateRun, PauseOut, PlanSettings, RaiseBudget, RunOut, ShotOut
from app.config import Settings
from app.db import get_session
from app.forecast.forecast import Forecast
from app.planning.schema import Plan
from app.runs.models import Job, Run, RunStatus, ShotRow
from app.runs.service import (
    ConfirmationRequired,
    InvalidSettings,
    InvalidState,
    RunNotFound,
    RunService,
)
from app.runs.tally import tally

router = APIRouter(prefix="/api")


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


def _background(app: FastAPI, run_id: str, action: str) -> None:
    """Run render_drafts / render_finals in a fresh session (the request's is closed)."""
    with Session(app.state.engine) as session:
        service = build_service(app, session)
        if action == "drafts":
            service.render_drafts(run_id)
        else:
            service.render_finals(run_id)


# ---- response building ----------------------------------------------------------


def _media_url(settings: Settings, video_path: str | None) -> str | None:
    """media_dir/<run>/<job>.mp4 -> /api/media/<run>/<job>.mp4 (the static mount)."""
    if video_path is None:
        return None
    relative = Path(video_path).relative_to(settings.media_dir)
    return f"/api/media/{relative.as_posix()}"


def _job_url(session: Session, settings: Settings, job_id: str | None) -> str | None:
    job = session.get(Job, job_id) if job_id else None
    return _media_url(settings, job.video_path) if job else None


def to_run_out(service: RunService, run: Run) -> RunOut:
    session, settings = service.session, service.settings
    session.refresh(run)
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
    reasons = (
        {shot.index: shot.model_reason for shot in Plan.model_validate_json(run.plan_json).shots}
        if run.plan_json
        else {}
    )
    shots = [
        ShotOut(
            id=row.id, index=row.index, description=row.description, prompt=row.prompt,
            model=row.model, model_reason=reasons.get(row.index, ""), seconds=row.seconds,
            status=row.status.value, policy=row.policy, policy_reason=row.policy_reason,
            draft_attempts=row.draft_attempts,
            draft_url=_job_url(session, settings, row.draft_job_id),
            final_url=_job_url(session, settings, row.final_job_id),
        )
        for row in sorted(rows, key=lambda row: row.index)
    ]
    has_forecast = run.forecast_json is not None
    return RunOut(
        id=run.id,
        status=run.status.value,
        idea=run.idea,
        coming_soon_suggestion=run.coming_soon_suggestion,
        budget=run.budget,
        final_resolution=run.final_resolution,
        forecast=Forecast.model_validate_json(run.forecast_json) if run.forecast_json else None,
        tally=tally(session, run, service.gate) if has_forecast else None,
        shots=shots,
        pause=(
            PauseOut(needed=run.pause_needed, reason=run.pause_reason or "")
            if run.status == RunStatus.PAUSED_BUDGET
            else None
        ),
        video_url=f"/api/runs/{run.id}/video" if run.status == RunStatus.FINAL_READY else None,
        demo_mode=settings.demo_mode,
    )


# ---- routes ---------------------------------------------------------------------


@router.post("/runs", status_code=201)
def create_run(body: CreateRun, service: RunService = Depends(get_service)) -> RunOut:
    return to_run_out(service, service.create_run(body.idea, body.preset))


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
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    before = service.get_run(run_id).status
    if before == RunStatus.COMING_SOON:
        raise InvalidState("Only a PLANNED run can be approved; this one is COMING_SOON")
    run = service.approve(run_id)
    # Only the click that moved PLANNED -> DRAFTING starts renders; a double click does not.
    if before == RunStatus.PLANNED:
        background.add_task(_background, request.app, run_id, "drafts")
    return to_run_out(service, run)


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
    background.add_task(_background, request.app, run_id, "drafts")
    return to_run_out(service, run)


@router.post("/runs/{run_id}/budget")
def raise_budget(
    run_id: str,
    body: RaiseBudget,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    was_paused = service.get_run(run_id).status == RunStatus.PAUSED_BUDGET
    run = service.raise_budget(run_id, body.budget, body.confirm)
    # Only a paused run has an interrupted render to resume.
    if was_paused and run.status == RunStatus.DRAFTING:
        background.add_task(_background, request.app, run_id, "drafts")
    elif was_paused and run.status == RunStatus.FINALIZING:
        background.add_task(_background, request.app, run_id, "finals")
    return to_run_out(service, run)


@router.post("/runs/{run_id}/finalize", status_code=202)
def finalize(
    run_id: str,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    was_finalizing = service.get_run(run_id).status == RunStatus.FINALIZING
    run = service.finalize(run_id)
    if not was_finalizing:
        background.add_task(_background, request.app, run_id, "finals")
    return to_run_out(service, run)


@router.get("/runs/{run_id}/video")
def download_video(run_id: str, service: RunService = Depends(get_service)) -> FileResponse:
    run = service.get_run(run_id)
    if run.status != RunStatus.FINAL_READY or run.video_path is None:
        raise InvalidState(f"The video is ready only when the run is FINAL_READY; it is {run.status.value}")
    return FileResponse(
        run.video_path,
        media_type="video/mp4",
        filename=f"imagine-engine-{run.id[:8]}.mp4",
    )

