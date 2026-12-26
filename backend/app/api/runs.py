"""HTTP routes for runs. Thin on purpose: each route calls one RunService method.

Long renders run as background tasks. A task never reuses the request's session
(it is closed when the response is sent); it opens its own from the app's engine.
A route schedules a render only when its call actually changed the run's state
(Transition.changed), and every render goes through the app's RenderScheduler, so a
double click never starts two renders of one run.
"""

import json
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.routing import APIRoute
from sqlmodel import Session

from app.anchor.upload import InvalidUpload
from app.api.schemas import (
    AcceptAnchor,
    ApproveRun,
    BriefVerdictOut,
    ConfirmEdit,
    ConfirmFeedback,
    CreateRun,
    CutOut,
    EditOut,
    EditRequest,
    EditShotOut,
    FeedbackIn,
    ItemVerdictOut,
    PauseOut,
    PlanningOut,
    PlanSettings,
    ProgressOut,
    PromptChangeOut,
    RaiseBudget,
    RunOut,
    RunSummaryOut,
    ShotOut,
    TakeOut,
)
from app.checks.brief_check import StoredCheck
from app.config import Settings
from app.db import get_session, read_snapshot
from app.planning.schema import Brief
from app.runs.cuts import steps_of
from app.runs.final_edits import FinalEditor
from app.runs.models import FinalEdit, PromptChange, Run, RunStatus, utc_now
from app.runs.service import (
    ConfirmationRequired,
    InvalidSettings,
    InvalidState,
    PlannerUnavailable,
    RunNotFound,
    RunService,
)
from app.runs.tally import Tally, raise_options

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

RenderKind = Literal["drafts", "finals", "edit"]

# Seconds between polls of a real Magic Hour job.
REAL_POLL_SECONDS = 5.0
UNEXPECTED_ERROR = "Unexpected error during rendering; see server log."


def install_error_handlers(app: FastAPI) -> None:
    """Map the service's domain errors to HTTP statuses."""

    async def not_found(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    async def conflict(_: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, InvalidState)
        return JSONResponse(status_code=409, content={"detail": exc.detail})

    async def bad_gateway(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    async def unprocessable(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    app.add_exception_handler(RunNotFound, not_found)
    app.add_exception_handler(InvalidState, conflict)
    app.add_exception_handler(ConfirmationRequired, unprocessable)
    app.add_exception_handler(InvalidSettings, unprocessable)
    app.add_exception_handler(InvalidUpload, unprocessable)
    app.add_exception_handler(PlannerUnavailable, bad_gateway)


def _check_out(check_json: str | None) -> BriefVerdictOut | None:
    if check_json is None:
        return None
    stored = StoredCheck.model_validate_json(check_json)
    verdict = stored.verdict
    return BriefVerdictOut(
        flagged=stored.flagged, label=stored.label, score=stored.score,
        items=[ItemVerdictOut(**i.model_dump()) for i in verdict.items] if verdict else [],
        avoid_seen=[ItemVerdictOut(**i.model_dump()) for i in verdict.avoid_seen] if verdict else [],
        broken=verdict.broken if verdict else None,
    )


def _change_out(change: PromptChange) -> PromptChangeOut:
    return PromptChangeOut(
        id=change.id, shot_id=change.shot_id, created_at=change.created_at,
        feedback=change.feedback, old_prompt=change.old_prompt, new_prompt=change.new_prompt,
        reason=change.reason, quote=change.quote,
        status=change.status,
        source=change.source,
    )


def _edit_out(edit: FinalEdit, new_cap: int | None) -> EditOut:
    return EditOut(
        id=edit.id, status=edit.status, request=edit.request,
        shots=[EditShotOut(**step.model_dump()) for step in steps_of(edit)],
        quote=edit.quote, new_cap=new_cap, balance=edit.balance, message=edit.message,
    )


def _video_url(run: Run) -> str | None:
    """Each version has its own address, so a browser never shows a cached older one."""
    if run.status != RunStatus.FINAL_READY:
        return None
    version = f"?v={run.current_cut_id}" if run.current_cut_id else ""
    return f"/api/runs/{run.id}/video{version}"


def build_service(app: FastAPI, session: Session) -> RunService:
    """One RunService per session, sharing the app's planner, catalog and SpendGate."""
    state = app.state
    return RunService(
        session, state.planner, state.catalog, state.gate, state.settings,
        # A real render takes a minute or more; asking every half second would only hit rate limits.
        poll_interval=(state.settings.poll_interval if state.settings.demo_mode
                       else max(state.settings.poll_interval, REAL_POLL_SECONDS)),
        check_factory=state.check_factory,
    )


def get_service(request: Request, session: Session = Depends(get_session)) -> RunService:
    return build_service(request.app, session)


def schedule_render(app: FastAPI, run_id: str, kind: RenderKind) -> None:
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
            elif kind == "finals":
                service.render_finals(run_id)
            else:
                FinalEditor(service, app.state.picture_checker).render(run_id)
    except Exception:
        logger.exception("Unexpected error during %s rendering for run %s", kind, run_id)
        if kind == "edit":
            # The finished video is still there; only the change failed.
            with Session(app.state.engine) as session:
                FinalEditor(build_service(app, session)).fail(run_id, UNEXPECTED_ERROR)
        else:
            _mark_failed(app, run_id)


def _mark_failed(app: FastAPI, run_id: str) -> None:
    """Fresh session: the failed pass's session may be mid-transaction or broken."""
    with Session(app.state.engine) as session:
        build_service(app, session).mark_failed(run_id, UNEXPECTED_ERROR)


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
    """Shape the service's read model as the JSON the frontend reads. No table reads here."""
    view = service.run_view(run)
    settings = service.settings
    run = view.run
    shots = [
        ShotOut(
            id=shot.row.id, index=shot.row.index, description=shot.row.description,
            prompt=shot.row.prompt, model=shot.row.model, model_reason=shot.model_reason,
            seconds=shot.row.seconds, status=shot.row.status.value, policy=shot.row.policy,
            policy_reason=shot.row.policy_reason, draft_attempts=shot.row.draft_attempts,
            covers=json.loads(shot.row.covers_json),
            draft_url=_media_url(settings, shot.draft_video_path),
            still_url=_media_url(settings, shot.still_path),
            final_url=_media_url(settings, shot.final_video_path),
            starts_at=shot.starts_at,
            removed=shot.removed,
            spent=sum(shot.charges),
            spent_formula=_spent_formula(shot.charges),
            remakes=shot.remakes,
            check=_check_out(shot.row.check_json),
            proposal=_change_out(shot.proposal) if shot.proposal else None,
            history=[_change_out(change) for change in shot.history],
        )
        for shot in view.shots
    ]
    return RunOut(
        id=run.id,
        status=run.status.value,
        idea=run.idea,
        coming_soon_suggestion=run.coming_soon_suggestion,
        brief=Brief.model_validate_json(run.brief_json) if run.brief_json else None,
        failure_reason=run.pause_reason if run.status == RunStatus.FAILED else None,
        budget=run.budget,
        final_resolution=run.final_resolution,
        forecast=view.forecast,
        tally=view.tally,
        anchor_url=_media_url(settings, run.anchor_path),
        anchor_source="uploaded" if run.anchor_source == "uploaded" else "generated",
        anchor_can_regenerate=view.anchor_can_regenerate,
        takes=[
            TakeOut(id=take.id, url=url)
            for take in view.takes
            if (url := _media_url(settings, take.video_path)) is not None
        ],
        take_price=view.take_price,
        still_price=view.still_price,
        progress=ProgressOut(
            percent=view.progress.percent, done=view.progress.done, total=view.progress.total,
            making=view.progress.making,
        ) if view.progress else None,
        shots=shots,
        pause=_pause_out(run, view.tally),
        video_url=_video_url(run),
        cuts=[CutOut(id=cut.id, number=cut.number, note=cut.note,
                     current=cut.id == run.current_cut_id) for cut in view.cuts],
        edit=_edit_out(view.edit, view.edit_new_cap) if view.edit else None,
        demo_mode=settings.demo_mode,
    )


# ---- routes ---------------------------------------------------------------------


@router.post("/runs", status_code=201)
def create_run(
    body: CreateRun, request: Request, service: RunService = Depends(get_service)
) -> RunOut:
    if body.id is None:
        return to_run_out(service, service.create_run(body.idea, body.preset))
    planning: dict[str, datetime] = request.app.state.planning
    if body.id in planning:
        raise InvalidState("This idea is already being planned.")
    planning[body.id] = utc_now()
    try:
        return to_run_out(service, service.create_run(body.idea, body.preset, body.id))
    finally:
        del planning[body.id]


@router.get("/runs/{run_id}/planning")
def planning_progress(
    run_id: str, request: Request, service: RunService = Depends(get_service)
) -> PlanningOut:
    """How far the planner is, while POST /api/runs with this id is still being answered."""
    started = request.app.state.planning.get(run_id)
    if started is None:
        raise RunNotFound(f"No idea is being planned with id {run_id}")
    return PlanningOut(percent=service.planning_percent(run_id, started))


@router.get("/runs")
def list_runs(
    limit: int = Query(default=10, ge=1, le=50),
    service: RunService = Depends(get_service),
) -> list[RunSummaryOut]:
    """Recent runs, newest first, so a user can get back to a run they left."""
    read_snapshot(service.session)
    return [
        RunSummaryOut(
            id=s.id, idea=s.idea, status=s.status, budget=s.budget, spent=s.spent,
            created_at=s.created_at,
        )
        for s in service.recent_runs(limit)
    ]


@router.get("/runs/{run_id}")
def get_run(run_id: str, service: RunService = Depends(get_service)) -> RunOut:
    read_snapshot(service.session)  # the run, its shots and jobs from one moment
    return to_run_out(service, service.get_run(run_id))


@router.patch("/runs/{run_id}/plan")
def update_plan(
    run_id: str, body: PlanSettings, service: RunService = Depends(get_service)
) -> RunOut:
    run = service.update_plan_settings(run_id, body.budget, body.final_resolution)
    return to_run_out(service, run)


@router.put("/runs/{run_id}/brief")
def edit_brief(
    run_id: str, body: Brief, service: RunService = Depends(get_service)
) -> RunOut:
    """Replace the brief before approval; the plan and forecast are remade from it."""
    return to_run_out(service, service.edit_brief(run_id, body))


# Room for the multipart framing around a file that is exactly at the limit.
_MULTIPART_OVERHEAD = 64 * 1024


class _RejectOversizedUpload(APIRoute):
    """Refuse a declared Content-Length over the upload limit before the body is read.

    FastAPI parses a multipart body before the route function runs, so this check has to
    sit in front of it. The post-read size check in validate_upload stays: a client can
    understate or omit Content-Length.
    """

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def guarded(request: Request) -> Response:
            max_mb = request.app.state.settings.anchor_max_upload_mb
            declared = request.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > max_mb * 1024 * 1024 + _MULTIPART_OVERHEAD:
                raise InvalidUpload(f"The file is larger than {max_mb} MB.")
            return await handler(request)

        return guarded


upload_router = APIRouter(prefix="/api", route_class=_RejectOversizedUpload)


@upload_router.post("/runs/{run_id}/anchor")
def upload_anchor(
    run_id: str, file: UploadFile, service: RunService = Depends(get_service)
) -> RunOut:
    """Use the user's own PNG/JPEG as the anchor image: free, so the forecast drops it.

    Starlette has already spooled the body to a temporary file (not to memory); here at
    most limit + 1 bytes are read into memory, enough to see the file is too big.
    """
    limit = service.settings.anchor_max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    return to_run_out(service, service.use_uploaded_anchor(run_id, data))


@router.post("/runs/{run_id}/anchor/regenerate", status_code=202)
def regenerate_anchor(
    run_id: str,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    result = service.regenerate_anchor(run_id)
    # Only an accepted call (the one regenerate) starts the pass that pays for the new
    # image; that pass stops in ANCHOR_READY again and buys no draft.
    background.add_task(schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, result.run)


@router.post("/runs/{run_id}/anchor/accept", status_code=202)
def accept_anchor(
    run_id: str,
    request: Request,
    background: BackgroundTasks,
    body: AcceptAnchor | None = None,
    service: RunService = Depends(get_service),
) -> RunOut:
    """The user picked the look: only now is anything made from it."""
    result = service.accept_anchor(run_id, body.take_id if body else None)
    if result.changed:  # a repeat click starts nothing
        background.add_task(schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, result.run)


@router.post("/runs/{run_id}/previews/accept", status_code=202)
def accept_previews(
    run_id: str,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    """The user is happy with the shot pictures: only now is video bought."""
    result = service.accept_previews(run_id)
    if result.changed:
        background.add_task(schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, result.run)


@router.post("/runs/{run_id}/shots/{shot_id}/still", status_code=202)
def redo_still(
    run_id: str,
    shot_id: str,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    result = service.redo_still(run_id, shot_id)
    background.add_task(schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, result.run)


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
        background.add_task(schedule_render, request.app, run_id, "drafts")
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
    background.add_task(schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, run)


@router.post("/runs/{run_id}/shots/{shot_id}/feedback", status_code=201)
def propose_feedback(
    run_id: str, shot_id: str, body: FeedbackIn, service: RunService = Depends(get_service)
) -> PromptChangeOut:
    """One LLM call (zero credits) rewrites this shot's prompt; the user confirms before
    anything is spent."""
    return _change_out(service.propose_feedback(run_id, shot_id, body.feedback))


@router.post("/runs/{run_id}/shots/{shot_id}/feedback/{change_id}/confirm", status_code=202)
def confirm_feedback(
    run_id: str,
    shot_id: str,
    change_id: str,
    body: ConfirmFeedback,
    request: Request,
    background: BackgroundTasks,
    service: RunService = Depends(get_service),
) -> RunOut:
    result = service.confirm_feedback(run_id, shot_id, change_id, body.quote)
    if result.changed:  # the re-roll goes through the same render pass as a Regenerate
        background.add_task(schedule_render, request.app, run_id, "drafts")
    return to_run_out(service, result.run)


@router.post("/runs/{run_id}/shots/{shot_id}/feedback/{change_id}/cancel", status_code=204)
def cancel_feedback(
    run_id: str, shot_id: str, change_id: str, service: RunService = Depends(get_service)
) -> Response:
    service.cancel_feedback(run_id, shot_id, change_id)
    return Response(status_code=204)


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
        background.add_task(schedule_render, request.app, run_id, "drafts")
    elif result.changed and run.status == RunStatus.FINALIZING:
        background.add_task(schedule_render, request.app, run_id, "finals")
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
        background.add_task(schedule_render, request.app, run_id, "finals")
    return to_run_out(service, result.run)


def get_editor(service: RunService = Depends(get_service)) -> FinalEditor:
    return FinalEditor(service)


@router.post("/runs/{run_id}/edits", status_code=201)
def request_edit(
    run_id: str, body: EditRequest, editor: FinalEditor = Depends(get_editor)
) -> RunOut:
    """Type a change to the finished video. A look change is made here, for 0 credits; a
    remake comes back as a proposal with its price."""
    return to_run_out(editor.service, editor.request(
        run_id, body.request, body.shot_id, body.on_screen))


@router.post("/runs/{run_id}/edits/{edit_id}/confirm", status_code=202)
def confirm_edit(
    run_id: str,
    edit_id: str,
    body: ConfirmEdit,
    request: Request,
    background: BackgroundTasks,
    editor: FinalEditor = Depends(get_editor),
) -> RunOut:
    result = editor.confirm(run_id, edit_id, body.quote, body.new_cap, body.prompts)
    if result.changed:  # a second press buys nothing
        background.add_task(schedule_render, request.app, run_id, "edit")
    return to_run_out(editor.service, result.run)


@router.post("/runs/{run_id}/edits/{edit_id}/balance")
def check_edit_balance(
    run_id: str, edit_id: str, editor: FinalEditor = Depends(get_editor)
) -> RunOut:
    """Look at the account again before offering the remake. Free."""
    return to_run_out(editor.service, editor.check_balance(run_id, edit_id))


@router.post("/runs/{run_id}/edits/{edit_id}/cancel")
def cancel_edit(
    run_id: str, edit_id: str, editor: FinalEditor = Depends(get_editor)
) -> RunOut:
    return to_run_out(editor.service, editor.cancel(run_id, edit_id))


@router.post("/runs/{run_id}/shots/{shot_id}/remove")
def remove_shot(
    run_id: str, shot_id: str, editor: FinalEditor = Depends(get_editor)
) -> RunOut:
    """Delete a shot from the finished video. Free; the version before it stays."""
    return to_run_out(editor.service, editor.remove_shot(run_id, shot_id))


@router.post("/runs/{run_id}/cuts/{cut_id}/use")
def use_cut(run_id: str, cut_id: str, editor: FinalEditor = Depends(get_editor)) -> RunOut:
    """Show another version of the finished video. Free."""
    return to_run_out(editor.service, editor.use_cut(run_id, cut_id))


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

