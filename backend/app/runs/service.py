"""RunService: turns an idea into a finished video, one persisted Run at a time.

idea -> route -> plan (validated) -> forecast -> approve -> review renders -> per-shot
approve/reject -> finalize -> final renders -> assembled MP4 -> tally.

Every paid call goes through SpendGate. This module never does budget maths itself:
the gate decides whether a render fits, and this module only reacts (pausing the run
when the gate says no). The LLM (the Planner) only plans; it never touches spend.
"""

import json
import logging
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol, TypedDict
from uuid import uuid4

from sqlalchemy import ColumnElement, CursorResult, Update, update
from sqlmodel import Session, col, select

from app import progress
from app.anchor.prompt import anchor_prompt, still_prompt
from app.anchor.upload import validate_upload
from app.assembly.assemble import assemble
from app.budget.ledger import BudgetExceeded, BudgetFrozen
from app.catalog.catalog import Catalog
from app.config import Settings
from app.forecast.forecast import Forecast, forecast, reroll_rate_source
from app.job_kind import ANCHOR_SHOT_ID
from app.llm.explain import explain_llm_failure
from app.llm.validated import LlmFailed
from app.media import clip_seconds
from app.planning.planner import Planner
from app.planning.schema import Brief, Plan, Shot
from app.providers.base import JobSpec, ProviderRejected
from app.runs.cuts import current_clips, cuts_of, latest_edit, new_cap, rendering_edit, steps_of
from app.runs.models import (
    BudgetChange,
    Cut,
    FinalEdit,
    Job,
    JobKind,
    JobState,
    LlmCall,
    PromptChange,
    Run,
    RunStatus,
    ShotRow,
    ShotStatus,
    utc_now,
)
from app.runs.tally import Tally, tally
from app.spend.gate import HOLDING_STATES, SpendGate, UnapprovedRun, UnvalidatedPlan

logger = logging.getLogger(__name__)

# Shown on a run whose planner never produced a valid brief or plan.
FAILED_PLANNER_REASON = "The planner could not make a valid plan"
# How long to keep polling one render before giving up on it. A render we gave up on
# keeps its credits held (its job stays SUBMITTED): the provider may still charge.
MAX_WAIT_SECONDS = 1800.0
# Spec F9: a failed final is retried once, so two tries in total.
FINAL_TRIES = 2

# Shots render_drafts picks up: never rendered, or rejected by the user. A FAILED shot
# waits for the user's Regenerate (reject_shot), so a resume never re-buys it silently.
_NEEDS_REVIEW_RENDER = (ShotStatus.PENDING, ShotStatus.REJECTED)
# While any shot is in one of these, review renders are still owed, so the run stays
# DRAFTING. FAILED is not here: it needs the user, and the UI only offers Regenerate
# once the run is DRAFTS_READY.
_STILL_RENDERING = (ShotStatus.PENDING, ShotStatus.DRAFTING, ShotStatus.REJECTED)
# States in which the budget can be raised mid-run (PLANNED uses update_plan_settings).
_IN_PROGRESS = (
    RunStatus.DRAFTING,
    RunStatus.ANCHOR_READY,
    RunStatus.PREVIEWS_READY,
    RunStatus.DRAFTS_READY,
    RunStatus.FINALIZING,
    RunStatus.PAUSED_BUDGET,
)


class RunNotFound(Exception):
    """No run (or no shot in that run) has this id. Maps to 404."""


class InvalidState(Exception):
    """The run or shot is not in the state this action needs. Maps to 409."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


def not_enough(balance: int, needed: int) -> str:
    return (f"You have {balance:,} Magic Hour credits and this needs {needed:,}. "
            "Nothing was bought.")


class ConfirmationRequired(Exception):
    """Raising the budget mid-run needs explicit confirmation (spec F6). Maps to 422."""

    def __init__(self) -> None:
        super().__init__("Raising the budget needs confirm=true")


class PlannerUnavailable(Exception):
    """The planner could not make a valid plan for an edit; nothing was changed. Maps to 502."""


class InvalidSettings(ValueError):
    """A budget or final resolution the ledger or catalog refuses. Maps to 422."""


@dataclass(frozen=True)
class RenderAttempt:
    """How one render try ended.

    job is None when submit itself failed. outcome_unknown is True when the provider
    may still charge for it (an ambiguous submit error, a timeout, a poll error): its
    credits stay held, and retrying would risk paying twice.
    """

    job: Job | None
    outcome_unknown: bool

    @property
    def succeeded(self) -> bool:
        return self.job is not None and self.job.state == JobState.SUCCEEDED


@dataclass(frozen=True)
class CheckResult:
    flagged: bool
    label: str
    score: float | None
    # What the check stores on the shot (ShotRow.check_json); None stores nothing.
    details_json: str | None = None
    # For a flagged shot: why, in words. It becomes the feedback of a proposed fix.
    reason: str | None = None


class DraftCheck(Protocol):
    """An automatic check on a review render (drift, frozen subject: Phase 2)."""

    def check(self, shot: ShotRow, video: Path) -> CheckResult: ...


# Feedback (and a flag's reason) is stored and sent to the planner at most this long.
FEEDBACK_MAX_CHARS = 500
# A shot can be given feedback while it waits for a verdict, or after a render failed.
_FEEDBACK_SHOT_STATES = (ShotStatus.DRAFT_READY, ShotStatus.FAILED)

# The Idea screen's "Recent runs" list quotes only the start of each idea.
SUMMARY_IDEA_CHARS = 120
# How many recent durations the progress estimate learns from.
RECENT_TIMES = 10


@dataclass(frozen=True)
class RunSummary:
    """One line of the recent-runs list: enough to find a run and go back to it."""

    id: str
    idea: str
    status: str
    budget: int
    spent: int
    created_at: datetime


@dataclass(frozen=True)
class ShotView:
    """One shot as the screens show it: the row, plus what other tables say about it."""

    row: ShotRow
    model_reason: str
    # Files on disk; the API turns them into /api/media URLs.
    draft_video_path: str | None
    final_video_path: str | None
    # Real charges for this shot, in render order, counted like the ledger counts spent.
    charges: list[int]
    # The rewrite waiting for the user's confirm, and the applied/cancelled ones (newest first).
    proposal: PromptChange | None = None
    history: tuple[PromptChange, ...] = ()
    still_path: str | None = None
    # How often this shot was bought again after the video was finished.
    remakes: int = 0
    # Where this shot begins in the finished video, in seconds; None until it is finished.
    starts_at: float | None = None
    # Deleted from the version on screen.
    removed: bool = False


def _with_starts(shots: list[ShotView]) -> list[ShotView]:
    """Each shot with where it begins in the joined video, from the clips' real lengths."""
    at = 0.0
    placed = []
    for shot in shots:
        if shot.removed:
            placed.append(shot)
            continue
        placed.append(replace(shot, starts_at=round(at, 2)))
        real = clip_seconds(shot.final_video_path) if shot.final_video_path else None
        at += real if real is not None else shot.row.seconds
    return placed


Making = Literal["looks", "pictures", "clips", "final", "edit"]


@dataclass(frozen=True)
class RunProgress:
    """How far the work going on now is: `done` of `total` things, and an estimate."""

    percent: int
    done: int
    total: int
    making: Making


@dataclass(frozen=True)
class RunView:
    """Everything a run's screens need, read in one place (the API layer reads no tables)."""

    run: Run
    shots: list[ShotView]
    forecast: Forecast | None
    tally: Tally | None
    # True only while the run waits at the anchor checkpoint and the one regenerate is unused.
    anchor_can_regenerate: bool = False
    # Every finished take of the main shot, oldest first.
    takes: tuple[Job, ...] = ()
    # What one more picture costs (a take or a shot's).
    take_price: int = 0
    still_price: int = 0
    # None when nothing is being made.
    progress: RunProgress | None = None
    # Every version of the finished video, oldest first; empty until it is first changed.
    cuts: tuple[Cut, ...] = ()
    # The newest typed change, unless the user cancelled it.
    edit: FinalEdit | None = None
    # The cap a proposed remake needs; None when it fits under the current one.
    edit_new_cap: int | None = None


@dataclass(frozen=True)
class PendingRender:
    """A render pass the app must start after a restart to carry a run on."""

    run_id: str
    kind: Literal["drafts", "finals", "edit"]


@dataclass(frozen=True)
class Transition:
    """A run after a state-changing call, and whether THIS call made the change.

    The API starts a background render only when changed is True, so a double click
    (or two overlapping requests) starts one render, not two.
    """

    run: Run
    changed: bool


class _PicturePrices(TypedDict):
    anchor: int
    takes: int
    still: int


def _aware(moment: datetime) -> datetime:
    """SQLite gives times back without their zone; they are all stored as UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _seconds_since(moment: datetime) -> float:
    return (utc_now() - moment).total_seconds()


class RunService:
    def __init__(
        self,
        session: Session,
        planner: Planner,
        catalog: Catalog,
        gate: SpendGate,
        settings: Settings,
        checks: Sequence[DraftCheck] | None = None,
        poll_interval: float = 0.0,
        check_factory: Callable[[Run], Sequence[DraftCheck]] | None = None,
    ) -> None:
        self.session = session
        self.planner = planner
        self.catalog = catalog
        self.gate = gate
        self.settings = settings
        # None instead of a [] default: a mutable default is shared by every instance.
        self.checks: list[DraftCheck] = list(checks) if checks is not None else []
        self.poll_interval = poll_interval
        # Per-run checks (the on-brief check needs the run's brief), added to `checks`.
        self.check_factory = check_factory

    def get_run(self, run_id: str) -> Run:
        """Public lookup for the API layer. Raises RunNotFound."""
        return self._get_run(run_id)

    def run_view(self, run: Run) -> RunView:
        """The read model behind GET /api/runs/{id} and every other run response."""
        self.session.refresh(run)
        reasons = (
            {shot.index: shot.model_reason for shot in Plan.model_validate_json(run.plan_json).shots}
            if run.plan_json
            else {}
        )
        charges = self._charges_by_shot(run.id)
        changes = self._changes_by_shot(run.id)
        clips = {clip.shot_id: clip.path for clip in current_clips(self.session, run)}
        remakes = self._remakes_by_shot(run.id)
        edit = latest_edit(self.session, run.id)
        shots = [
            ShotView(
                row=row,
                model_reason=reasons.get(row.index, ""),
                draft_video_path=self._video_path(row.draft_job_id),
                final_video_path=clips.get(row.id) or self._video_path(row.final_job_id),
                charges=charges.get(row.id, []),
                proposal=next((c for c in changes.get(row.id, []) if c.status == "proposed"), None),
                history=tuple(c for c in changes.get(row.id, []) if c.status != "proposed"),
                still_path=self._still_path(row),
                remakes=remakes.get(row.id, 0),
                removed=bool(clips) and row.id not in clips,
            )
            for row in self._shots(run.id)
        ]
        if run.status == RunStatus.FINAL_READY:
            shots = _with_starts(shots)
        return RunView(
            run=run,
            shots=shots,
            forecast=Forecast.model_validate_json(run.forecast_json) if run.forecast_json else None,
            tally=tally(self.session, run, self.gate) if run.forecast_json is not None else None,
            anchor_can_regenerate=self._anchor_can_regenerate(run),
            takes=tuple(self._finished_takes(run)),
            take_price=self.catalog.cheapest_image()[2],
            still_price=self.catalog.cheapest_edit()[2],
            progress=self._progress(run),
            cuts=tuple(cuts_of(self.session, run.id)),
            edit=edit,
            edit_new_cap=new_cap(self.gate.ledger_for(self.session, run), edit) if edit else None,
        )

    # ---- progress ----------------------------------------------------------------

    def planning_percent(self, run_id: str, started: datetime) -> int:
        """How far the planner is with this idea, from the answers it has logged so far."""
        answers = self.session.exec(
            select(LlmCall).where(LlmCall.run_id == run_id, col(LlmCall.valid).is_(True))
        ).all()
        finished = {call.purpose: _aware(call.created_at) for call in answers}
        steps = progress.PLANNING_STEPS
        done = sum(1 for step in steps if step in finished)
        since = max([started, *finished.values()])
        typical = [self._usual_answer(step, guess) for step, guess in steps.items()]
        return min(99, progress.percent(typical, done, _seconds_since(since)))

    def _usual_answer(self, purpose: str, guess: float) -> float:
        recent = self.session.exec(
            select(LlmCall.seconds)
            .where(LlmCall.purpose == purpose, col(LlmCall.seconds).is_not(None))
            .order_by(col(LlmCall.created_at).desc()).limit(RECENT_TIMES)
        ).all()
        return progress.usual([value for value in recent if value is not None], guess)

    def _usual_job(self, kind: JobKind, guess: float | None = None) -> float:
        recent = self.session.exec(
            select(Job)
            .where(Job.kind == kind, col(Job.finished_at).is_not(None))
            .order_by(col(Job.created_at).desc()).limit(RECENT_TIMES)
        ).all()
        times = [(job.finished_at - job.created_at).total_seconds()
                 for job in recent if job.finished_at is not None]
        return progress.usual(times, guess or progress.JOB_SECONDS[kind.value])

    def _edit_progress(self, run: Run) -> RunProgress | None:
        edit = rendering_edit(self.session, run.id)
        if edit is None or edit.started_at is None:
            return None
        total = len(steps_of(edit))
        jobs = self.session.exec(
            select(Job).where(Job.run_id == run.id, Job.kind == JobKind.REMAKE,
                              col(Job.created_at) >= edit.started_at)
        ).all()
        done = min(sum(job.state not in HOLDING_STATES for job in jobs), total)
        current = next((job for job in jobs if job.state in HOLDING_STATES), None)
        since = _aware(current.created_at if current else edit.started_at)
        # Until this computer has remade a clip, a full-quality one is the best guess.
        typical = self._usual_job(JobKind.REMAKE, self._usual_job(JobKind.FINAL))
        estimate = progress.percent([typical] * max(total, 1), done, _seconds_since(since))
        return RunProgress(percent=min(99, estimate), done=done, total=total, making="edit")

    def _progress(self, run: Run) -> RunProgress | None:
        if run.status == RunStatus.FINAL_READY:
            return self._edit_progress(run)
        if run.status not in (RunStatus.DRAFTING, RunStatus.FINALIZING):
            return None
        shots = self._shots(run.id)
        making: Making
        if run.status == RunStatus.FINALIZING:
            making = "final"
            kind, total = JobKind.FINAL, len(shots)
            done = sum(shot.status == ShotStatus.FINAL_READY for shot in shots)
        elif self._owes_takes(run):
            making = "looks"
            kind, total = JobKind.ANCHOR, self._wanted_takes(run)
            done = min(len(self._finished_takes(run)), total)
        elif self._owes_stills(run):
            making = "pictures"
            kind, total = JobKind.STILL, len(shots)
            done = sum(shot.still_done for shot in shots)
        else:
            making = "clips"
            kind, total = JobKind.DRAFT, len(shots)
            done = sum(shot.status not in _STILL_RENDERING for shot in shots)
        current = self.session.exec(
            select(Job).where(Job.run_id == run.id, col(Job.state).in_(HOLDING_STATES))
            .order_by(col(Job.created_at).desc())
        ).first()
        if current is not None and kind == JobKind.STILL and done > 0:
            done -= 1  # a shot is marked before its picture is bought
        elapsed = _seconds_since(_aware(current.created_at)) if current is not None else 0.0
        if current is not None:
            kind = current.kind  # a shot without a draft goes straight to full quality
        estimate = progress.percent([self._usual_job(kind)] * max(total, 1), done, elapsed)
        return RunProgress(percent=min(99, estimate), done=done, total=total, making=making)

    def _anchor_can_regenerate(self, run: Run) -> bool:
        return (
            run.status == RunStatus.ANCHOR_READY
            and run.anchor_source == "generated"
            and run.anchor_path is not None
            and not run.anchor_regenerated
        )

    def _video_path(self, job_id: str | None) -> str | None:
        job = self.session.get(Job, job_id) if job_id else None
        return job.video_path if job else None

    def _charges_by_shot(self, run_id: str) -> dict[str, list[int]]:
        """Real charges per shot, in render order, counted the way the ledger counts
        spent (succeeded jobs only)."""
        jobs = self.session.exec(
            select(Job)
            .where(Job.run_id == run_id, Job.state == JobState.SUCCEEDED)
            .order_by(col(Job.created_at))
        ).all()
        charges: dict[str, list[int]] = {}
        for job in jobs:
            charges.setdefault(job.shot_id, []).append(job.charged or 0)
        return charges

    def _remakes_by_shot(self, run_id: str) -> dict[str, int]:
        jobs = self.session.exec(
            select(Job).where(Job.run_id == run_id, Job.kind == JobKind.REMAKE,
                              Job.state == JobState.SUCCEEDED)
        ).all()
        return dict(Counter(job.shot_id for job in jobs))

    def _changes_by_shot(self, run_id: str) -> dict[str, list[PromptChange]]:
        """Every prompt change of the run per shot, newest first."""
        rows = self.session.exec(
            select(PromptChange)
            .where(PromptChange.run_id == run_id)
            .order_by(col(PromptChange.created_at).desc(), col(PromptChange.id))
        ).all()
        grouped: dict[str, list[PromptChange]] = {}
        for change in rows:
            grouped.setdefault(change.shot_id, []).append(change)
        return grouped

    def recent_runs(self, limit: int) -> list[RunSummary]:
        """The newest `limit` runs. Spent comes from the gate's ledger, like the tally."""
        runs = self.session.exec(
            select(Run).order_by(col(Run.created_at).desc()).limit(limit)
        ).all()
        return [
            RunSummary(
                id=run.id,
                idea=run.idea[:SUMMARY_IDEA_CHARS],
                status=run.status.value,
                budget=run.budget,
                spent=self.gate.ledger_for(self.session, run).spent,
                created_at=run.created_at,
            )
            for run in runs
        ]

    def mark_failed(self, run_id: str, reason: str) -> None:
        """Fail a run after an unexpected error, so the UI stops waiting on it.

        A run that no longer exists is ignored: there is nothing left to tell anyone.
        """
        run = self.session.get(Run, run_id)
        if run is None:
            return
        run.status = RunStatus.FAILED
        run.pause_reason = reason
        self.session.commit()

    # ---- after a restart ---------------------------------------------------------

    def recover_after_restart(self) -> list[PendingRender]:
        """Carry on the runs a restart caught mid-render; return the passes to start.

        Called once at startup, after SpendGate.reconcile and before any request.
        A render pass lives in the process, so after a restart nothing would ever move a
        run out of DRAFTING or FINALIZING. For each shot caught mid-render:

        - no job holding credits (it never reached the provider, or reconcile released
          it): the shot goes back to PENDING (review render) or APPROVED (final), so the
          next pass renders it again;
        - a job still SUBMITTING / SUBMITTED: the provider may still charge for it and
          we can't ask it how it ended (the demo provider forgets its jobs), so the shot
          FAILS with its credits held. They are never released here.

        Then a DRAFTING run either becomes DRAFTS_READY (the user can act) or gets a new
        drafts pass; a FINALIZING run gets a new finals pass, or FAILS if a final's
        outcome is unknown, exactly as render_finals does when it meets one.
        """
        pending: list[PendingRender] = []
        stuck_runs = self.session.exec(
            select(Run).where(col(Run.status).in_((RunStatus.DRAFTING, RunStatus.FINALIZING)))
        ).all()
        for run in stuck_runs:
            jobs = self.session.exec(select(Job).where(Job.run_id == run.id)).all()
            held = {job.shot_id: job for job in jobs if job.state in HOLDING_STATES}
            if ANCHOR_SHOT_ID in held and not self._finished_takes(run):
                # The anchor image may still be charged and we can't ask the provider how
                # it ended, so the run stops with its credits held, as for an unknown final.
                run.status = RunStatus.FAILED
                run.pause_reason = (
                    "The anchor image was interrupted by a restart and its outcome is "
                    "unknown, so the run stopped. Its credits stay held until the "
                    "provider settles it."
                )
                self.session.commit()
                continue
            if run.anchor_path is None and run.anchor_claimed:
                run.anchor_claimed = False  # the purchase never reached the provider
                self.session.commit()
            unknown_final: ShotRow | None = None
            for shot in self._shots(run.id):
                if shot.status not in (ShotStatus.DRAFTING, ShotStatus.FINALIZING):
                    continue
                job = held.get(shot.id)
                if job is None:
                    shot.status = (
                        ShotStatus.PENDING if shot.status == ShotStatus.DRAFTING
                        else ShotStatus.APPROVED
                    )
                    continue
                if shot.status == ShotStatus.FINALIZING and unknown_final is None:
                    unknown_final = shot
                shot.status = ShotStatus.FAILED
                job.error = "outcome unknown after restart, credits held"
                logger.warning("Shot %s of run %s: job %s outcome unknown after restart "
                               "(credits held)", shot.index + 1, run.id, job.id)
            self.session.commit()

            if run.status == RunStatus.DRAFTING:
                self._mark_drafts_ready_if_done(run)
                if run.status == RunStatus.DRAFTING:
                    pending.append(PendingRender(run.id, "drafts"))
            elif unknown_final is not None:
                run.status = RunStatus.FAILED
                run.pause_reason = (
                    f"Shot {unknown_final.index + 1}'s final render was interrupted by a "
                    "restart and its outcome is unknown, so the run stopped. Its credits "
                    "stay held until the provider settles it."
                )
                self.session.commit()
            else:
                pending.append(PendingRender(run.id, "finals"))
        # A remake carries on by itself: FinalEditor.render reads what was already bought.
        editing = self.session.exec(select(FinalEdit).where(FinalEdit.status == "rendering")).all()
        pending.extend(PendingRender(edit.run_id, "edit") for edit in editing)
        return pending

    # ---- Plan screen -------------------------------------------------------------

    def create_run(self, idea: str, preset: str | None, run_id: str | None = None) -> Run:
        """Route the idea; plan, validate and forecast it if it is a Short.

        `run_id` lets the caller choose the id, so it can ask about the planning meanwhile."""
        if run_id is not None and self.session.get(Run, run_id) is not None:
            raise InvalidState("This idea was already sent; reload to see its run.")
        rate, source = reroll_rate_source(
            self.session, self.settings.reroll_rate, self.settings.reroll_min_runs
        )
        run = Run(
            idea=idea,
            preset=preset,
            status=RunStatus.PLANNED,
            budget=self.settings.default_budget,
            final_resolution=self.settings.default_final_resolution,
            reroll_rate=rate,
            reroll_source=source,
        )
        if run_id is not None:
            run.id = run_id
        # The run's id exists before its row does, so every LLM attempt is logged against it
        # even when the planner fails and the run is saved as FAILED.
        try:
            route = self.planner.route(idea, run_id=run.id)
            if route.recipe is None:
                run.status = RunStatus.COMING_SOON
                run.coming_soon_suggestion = route.suggestion
                self.session.add(run)
                self.session.commit()
                self.session.refresh(run)
                return run
            brief = self.planner.brief(idea, run_id=run.id).brief
            plan = self._make_plan(run, brief)
        except (LlmFailed, ValueError) as error:
            # No brief, no plan, no Job rows: nothing was ever submitted, so 0 credits.
            logger.warning("Planner failed for run %s: %s", run.id, error, exc_info=True)
            run.status = RunStatus.FAILED
            run.pause_reason = explain_llm_failure(error)  # the screen's title says the plan failed
            self.session.add(run)
            self.session.commit()
            self.session.refresh(run)
            return run

        # Forecast before saving anything, so an unsupported model fails without a half-made run.
        run_forecast = forecast(plan.shots, self.catalog, run.final_resolution, rate, source,
                                **self._picture_prices(run))
        run.brief_json = brief.model_dump_json()
        run.plan_json = plan.model_dump_json()
        run.plan_validated_at = utc_now()
        run.forecast_json = run_forecast.model_dump_json()
        self.session.add(run)
        self._add_shots(run.id, plan, run_forecast)
        self.session.commit()
        self.session.refresh(run)
        return run

    def _make_plan(self, run: Run, brief: Brief) -> Plan:
        """Plan from the brief and validate again here, whatever the planner claims: an
        LLM's output is untrusted. Raises ValueError if the plan and brief disagree."""
        plan = Plan.model_validate(
            self.planner.plan(run.idea, brief, run.preset, run_id=run.id).plan.model_dump()
        )
        plan.validate_against(brief)
        return plan

    def _add_shots(self, run_id: str, plan: Plan, run_forecast: Forecast) -> None:
        for shot, shot_forecast in zip(plan.shots, run_forecast.shots, strict=True):
            self.session.add(
                ShotRow(
                    run_id=run_id,
                    index=shot.index,
                    description=shot.description,
                    prompt=shot.prompt,
                    model=shot.model,
                    seconds=shot.seconds,
                    status=ShotStatus.PENDING,
                    policy=shot_forecast.policy,
                    policy_reason=shot_forecast.reason,
                    covers_json=json.dumps(shot.covers),
                )
            )

    def edit_brief(self, run_id: str, brief: Brief) -> Run:
        """Replace the brief before approval: re-plan, re-forecast and reset approved_at.

        Only a PLANNED run can be edited. The plan and forecast are made first (no write),
        then one conditional UPDATE ... WHERE status = 'PLANNED' swaps them in, so an approve
        that lands in between wins and the edit is refused with nothing written. Because the
        forecast changes, an approve sent with the old numbers is refused too.
        """
        run = self._get_run(run_id)
        if run.status != RunStatus.PLANNED:
            raise InvalidState(
                f"The brief can only be edited while the run is PLANNED; it is {run.status.value}"
            )
        # Everything the new forecast is priced with, read before the slow planner call. The
        # UPDATE below only matches if none of it changed meanwhile (a PATCH /plan can).
        priced_resolution = run.final_resolution
        priced_budget = run.budget
        priced_forecast = run.forecast_json
        priced_anchor_source = run.anchor_source
        priced_pictures = self._picture_prices(run)
        try:
            plan = self._make_plan(run, brief)
        except (LlmFailed, ValueError) as error:
            logger.warning("Re-plan failed for run %s: %s", run.id, error, exc_info=True)
            raise PlannerUnavailable(
                f"{FAILED_PLANNER_REASON}. {explain_llm_failure(error)} Your brief was not changed."
            ) from error
        rate, source = reroll_rate_source(
            self.session, self.settings.reroll_rate, self.settings.reroll_min_runs
        )
        try:
            run_forecast = forecast(plan.shots, self.catalog, priced_resolution, rate, source,
                                    **priced_pictures)
        except ValueError as error:
            raise InvalidSettings(str(error)) from error

        statement = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.PLANNED)
            .where(col(Run.final_resolution) == priced_resolution)
            .where(col(Run.budget) == priced_budget)
            .where(col(Run.forecast_json) == priced_forecast)
            .where(col(Run.anchor_source) == priced_anchor_source)
            .values(brief_json=brief.model_dump_json(), plan_json=plan.model_dump_json(),
                    plan_validated_at=utc_now(), forecast_json=run_forecast.model_dump_json(),
                    reroll_rate=rate, reroll_source=source, approved_at=None)
        )
        if self._execute(statement) != 1:
            self.session.rollback()
            self.session.refresh(run)
            if run.status == RunStatus.PLANNED:
                raise InvalidState(
                    "The plan settings changed while the brief was being re-planned, so "
                    "nothing was saved. Check the new numbers and edit the brief again."
                )
            raise InvalidState(
                f"The brief can only be edited while the run is PLANNED; it is {run.status.value}"
            )
        # Same transaction as the UPDATE above, which holds the write lock: a PLANNED run
        # has no jobs, so its shot rows can be swapped freely.
        for old in self._shots(run.id):
            self.session.delete(old)
        self.session.flush()
        self._add_shots(run.id, plan, run_forecast)
        self.session.commit()
        self.session.refresh(run)
        return run

    def update_plan_settings(
        self, run_id: str, budget: int | None, final_resolution: str | None
    ) -> Run:
        """Edit budget and/or final resolution before approval; re-forecast and re-decide policies.

        Everything is validated before anything is written, so a refused edit changes nothing.
        """
        run = self._get_run(run_id)
        if run.status != RunStatus.PLANNED:
            raise InvalidState("Plan settings can only be changed while the run is PLANNED")
        if run.plan_json is None:
            raise InvalidState("This run has no plan to re-forecast")

        resolution = final_resolution if final_resolution is not None else run.final_resolution
        rate, source = reroll_rate_source(
            self.session, self.settings.reroll_rate, self.settings.reroll_min_runs
        )
        plan = Plan.model_validate_json(run.plan_json)
        priced_anchor_source = run.anchor_source
        try:
            new_forecast = forecast(plan.shots, self.catalog, resolution, rate, source,
                                    **self._picture_prices(run))
        except ValueError as error:
            raise InvalidSettings(str(error)) from error

        new_budget = run.budget if budget is None else budget
        if new_budget != run.budget:
            self._check_budget(run, new_budget)

        # One conditional UPDATE: it only matches while the run is still PLANNED, so an
        # approve that lands after our check above can never have its numbers changed
        # under it. No match -> nothing is written and the edit is refused.
        statement = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.PLANNED)
            .where(col(Run.anchor_source) == priced_anchor_source)
            .values(budget=new_budget, final_resolution=resolution, reroll_rate=rate,
                    reroll_source=source, forecast_json=new_forecast.model_dump_json())
        )
        if self._execute(statement) != 1:
            self.session.rollback()
            self.session.refresh(run)
            raise InvalidState(
                "Plan settings can only be changed while the run is PLANNED; "
                f"it is {run.status.value}"
            )
        if new_budget != run.budget:
            self.session.add(BudgetChange(run_id=run.id, old_budget=run.budget,
                                          new_budget=new_budget, reason="Edited on the Plan screen"))
        self._copy_policies(run.id, new_forecast)
        self.session.commit()
        self.session.refresh(run)
        return run

    def approve(self, run_id: str, budget: int, forecast_total: int) -> Transition:
        """PLANNED -> DRAFTING, for exactly the budget and forecast the user saw.

        budget and forecast_total are the numbers on the user's screen when they clicked.
        If the plan was edited since (another tab, a slow request), approving would start
        spending on numbers nobody agreed to, so it is refused with 409 instead. The check
        and the write are one conditional UPDATE, so an edit can't slip in between.
        A second call (double click) after a successful approve changes nothing.
        A COMING_SOON run has no plan, so approving it is refused.
        """
        run = self._get_run(run_id)
        self.session.refresh(run)  # this session may hold an old copy of the run
        if run.status == RunStatus.COMING_SOON:
            raise InvalidState("Only a PLANNED run can be approved; this one is COMING_SOON")
        if run.status != RunStatus.PLANNED:
            return Transition(run, False)  # already approved: a double click
        shown_forecast = run.forecast_json
        current_total = Forecast.model_validate_json(shown_forecast).total if shown_forecast else 0
        if budget != run.budget or forecast_total != current_total:
            raise self._plan_changed(run.budget, current_total)
        if shown_forecast:
            planned = Forecast.model_validate_json(shown_forecast)
            self.require_credits(planned.total - planned.rerolls)  # the least it can cost

        changed = self._transition(
            run_id, RunStatus.PLANNED,
            where=(col(Run.budget) == budget, col(Run.forecast_json) == shown_forecast),
            status=RunStatus.DRAFTING, approved_at=utc_now(),
        )
        self.session.refresh(run)
        if not changed and run.status == RunStatus.PLANNED:
            # Still PLANNED, so the miss was a plan edit landing between our read and write.
            current_total = (
                Forecast.model_validate_json(run.forecast_json).total if run.forecast_json else 0
            )
            raise self._plan_changed(run.budget, current_total)
        return Transition(run, changed)

    @staticmethod
    def _plan_changed(budget: int, total: int) -> InvalidState:
        return InvalidState(
            f"The plan changed since you saw it: the budget is now {budget:,} credits and the "
            f"forecast {total:,} credits. Check the new numbers and approve again."
        )

    # ---- Drafts screen -----------------------------------------------------------

    def render_drafts(self, run_id: str) -> None:
        """Render a review render for every shot that needs one.

        A drafted shot gets a cheap DRAFT at its model's lowest resolution; a direct shot
        gets its FINAL at the run's resolution, which is reused if approved. One shot
        failing never stops the others; only a budget pause stops the loop.
        Does nothing unless the run is DRAFTING (e.g. a duplicate background call).

        A run with no anchor yet (just approved, or its anchor was regenerated) renders
        only the anchor and then stops in ANCHOR_READY: the user must accept it before any
        draft is bought. A budget pause there resumes into this same step, never past it.

        Invariant: no draft or final job is ever submitted for a run whose generated anchor
        the user has not accepted. The durable signal is Run.anchor_accepted (set by
        accept_anchor, or by uploading a photo); this method buys drafts only when it is
        True and otherwise moves to ANCHOR_READY and stops. A run whose forecast paid for shot
        pictures stops once more, at PREVIEWS_READY, until accept_previews. The finals pass is only reached
        from DRAFTS_READY, which needs drafts, which need that accept.
        """
        run = self._get_run(run_id)
        if run.status != RunStatus.DRAFTING:
            return
        # A run made before Phase 2 has no brief: it renders as it always did, never buying
        # an anchor image, and counts as accepted.
        legacy = run.brief_json is None
        if run.anchor_path is None and not legacy:
            self._ensure_anchor(run)  # saves the anchor and the stop in one UPDATE
            return
        if not run.anchor_accepted and not legacy:
            # A generated anchor the user has not accepted (e.g. a database a crash left
            # in DRAFTING): wait at the checkpoint, buy nothing.
            self._transition(run.id, RunStatus.DRAFTING, status=RunStatus.ANCHOR_READY)
            self.session.refresh(run)
            return
        if self._owes_stills(run):
            self._render_stills(run)
            return
        for shot in self._shots(run.id):
            if shot.status not in _NEEDS_REVIEW_RENDER:
                continue
            previous_status = shot.status
            # Committed before submitting so a concurrent call skips this shot.
            shot.status = ShotStatus.DRAFTING
            shot.check_json = None  # a re-roll never shows the previous draft's verdict
            self.session.commit()

            if shot.policy == "draft":
                kind, resolution = JobKind.DRAFT, self.catalog.lowest_resolution(shot.model)
            else:
                kind, resolution = JobKind.FINAL, run.final_resolution
            try:
                attempt = self._render(run, shot, kind, resolution)
            except (BudgetExceeded, BudgetFrozen) as error:
                shot.status = previous_status  # untouched, so it renders after a resume
                self._pause(run, error, RunStatus.DRAFTING)
                return

            job = attempt.job
            if job is None or not attempt.succeeded:
                shot.status = ShotStatus.FAILED
                if job is not None:
                    shot.draft_job_id = job.id
                self.session.commit()
                continue

            shot.draft_job_id = job.id
            if shot.policy == "direct":
                shot.final_job_id = job.id
            shot.draft_attempts += 1
            shot.status = ShotStatus.DRAFT_READY
            self.session.commit()
            reason = self._run_checks(shot, job)
            if reason is not None:
                self._propose_fix_for_flag(run.id, shot.id, reason)

        self._mark_drafts_ready_if_done(run)

    def require_credits(self, needed: int) -> None:
        """Before a paid step starts: can the account pay for all of it? Asked live, so a
        top-up counts at once. Without this, a step could buy its first part and be refused
        the rest. Raises InvalidState."""
        balance = self.gate.balance()
        if balance is not None and balance < needed:
            raise InvalidState(not_enough(balance, needed))

    def approve_shot(self, run_id: str, shot_id: str) -> Run:
        """DRAFT_READY -> APPROVED. Approving an approved shot again changes nothing."""
        run = self._get_run(run_id)
        self._require(run, (RunStatus.DRAFTING, RunStatus.DRAFTS_READY), "approve a shot")
        shot = self._get_shot(run, shot_id)
        if shot.status == ShotStatus.APPROVED:
            return run
        if shot.status != ShotStatus.DRAFT_READY:
            raise InvalidState(f"Only a DRAFT_READY shot can be approved; this one is {shot.status.value}")
        # Conditional, in one transaction with retiring the shot's open proposals: a proposal
        # was written against a draft the user has now accepted, so it can't be confirmed.
        approved = (
            update(ShotRow)
            .where(col(ShotRow.id) == shot.id)
            .where(col(ShotRow.status) == ShotStatus.DRAFT_READY)
            .values(status=ShotStatus.APPROVED)
        )
        if self._execute(approved) != 1:
            self.session.rollback()
            self.session.refresh(run)
            self.session.refresh(shot)
            if shot.status == ShotStatus.APPROVED:  # type: ignore[comparison-overlap]  # re-read after the refresh
                return run
            raise InvalidState(
                f"Shot {shot.index + 1} changed meanwhile (it is {shot.status.value}), "
                "so it was not approved."
            )
        self._execute(
            update(PromptChange)
            .where(col(PromptChange.shot_id) == shot.id)
            .where(col(PromptChange.status) == "proposed")
            .values(status="cancelled")
        )
        self.session.commit()
        self.session.refresh(shot)
        self._mark_drafts_ready_if_done(run)
        self.session.refresh(run)
        return run

    def reject_shot(self, run_id: str, shot_id: str) -> Run:
        """DRAFT_READY or FAILED -> REJECTED; the run goes back to DRAFTING.

        The caller schedules render_drafts, which re-renders only pending/rejected shots.
        A second reject of the same shot is refused, so two clicks cannot buy two renders.
        """
        run = self._get_run(run_id)
        self._require(run, (RunStatus.DRAFTING, RunStatus.DRAFTS_READY), "reject a shot")
        shot = self._get_shot(run, shot_id)
        if shot.status not in (ShotStatus.DRAFT_READY, ShotStatus.FAILED):
            raise InvalidState(
                f"Only a DRAFT_READY or FAILED shot can be rejected; this one is {shot.status.value}"
            )
        if not self._reject_updates(run, shot):
            self.session.rollback()
            self.session.refresh(run)
            self.session.refresh(shot)
            raise InvalidState(
                f"Shot {shot.index + 1} changed meanwhile (it is {shot.status.value}, the run "
                f"is {run.status.value}), so it was not rejected."
            )
        self.session.commit()
        self.session.refresh(run)
        return run

    def _reject_updates(self, run: Run, shot: ShotRow) -> bool:
        """The two conditional UPDATEs of a reject, in the caller's transaction; True if both hit.

        Two UPDATEs, both checked: the reads before may be stale. If another request
        approved this shot or started full quality meanwhile, nothing matches and the reject
        is refused, so a REJECTED shot can never end up in a FINALIZING run (which would
        render its final). The caller commits, or rolls back when this returns False.
        """
        run_back_to_drafting = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status).in_((RunStatus.DRAFTING, RunStatus.DRAFTS_READY)))
            .values(status=RunStatus.DRAFTING)
        )
        shot_rejected = (
            update(ShotRow)
            .where(col(ShotRow.id) == shot.id)
            .where(col(ShotRow.status).in_((ShotStatus.DRAFT_READY, ShotStatus.FAILED)))
            .values(status=ShotStatus.REJECTED, check_json=None)  # old verdict goes too
        )
        if self._execute(run_back_to_drafting) != 1 or self._execute(shot_rejected) != 1:
            return False
        # Any open proposal was written against the draft being thrown away: retire it, so
        # it can't be confirmed onto the next draft. (A confirm marks its own change applied
        # before calling this, so only stale ones are left open here.)
        self._execute(
            update(PromptChange)
            .where(col(PromptChange.shot_id) == shot.id)
            .where(col(PromptChange.status) == "proposed")
            .values(status="cancelled")
        )
        return True

    # ---- Per-shot feedback (spec F15) ----------------------------------------------

    def reroll_quote(self, run: Run, shot: ShotRow) -> int:
        """What re-rolling this shot costs now: the same spec _render builds, priced by the
        catalog. A drafted shot re-rolls as a draft, a direct shot as a full-quality render."""
        resolution = (
            self.catalog.lowest_resolution(shot.model)
            if shot.policy == "draft"
            else run.final_resolution
        )
        return self.catalog.cost(shot.model, resolution, shot.seconds)

    def propose_feedback(self, run_id: str, shot_id: str, feedback: str) -> PromptChange:
        """Rewrite one shot's prompt from the user's feedback and keep it as a proposal.

        Only while the run is DRAFTS_READY and the shot is reviewable (DRAFT_READY or FAILED:
        not rendering, not approved). It replaces any earlier open proposal for the shot.
        Nothing is bought; the user confirms (or cancels) next.
        """
        text = feedback.strip()
        if not 1 <= len(text) <= FEEDBACK_MAX_CHARS:
            raise InvalidSettings(f"Feedback must be 1 to {FEEDBACK_MAX_CHARS} characters.")
        return self._propose(run_id, shot_id, text, "user", (RunStatus.DRAFTS_READY,))

    def _propose(
        self, run_id: str, shot_id: str, feedback: str, source: str,
        run_states: Sequence[RunStatus],
    ) -> PromptChange:
        run = self._get_run(run_id)
        self.session.refresh(run)
        self._require(run, run_states, "give feedback on a shot")
        shot = self._get_shot(run, shot_id)
        self.session.refresh(shot)
        if shot.status not in _FEEDBACK_SHOT_STATES:
            raise InvalidState(
                f"Feedback needs a reviewable shot; this one is {shot.status.value}"
            )
        if run.brief_json is None or run.plan_json is None:
            raise InvalidState("This run has no brief to rewrite a prompt from.")
        brief = Brief.model_validate_json(run.brief_json)
        plan_shot = next(s for s in Plan.model_validate_json(run.plan_json).shots
                         if s.index == shot.index)
        old_prompt = shot.prompt
        current = plan_shot.model_copy(update={"prompt": old_prompt, "covers": json.loads(shot.covers_json)})
        quote = self.reroll_quote(run, shot)
        shot_state = shot.status
        # Nothing may be pending while the planner runs: the rewrite takes seconds and its own
        # LlmCall log needs the write lock. End the transaction, call, then write briefly.
        self.session.commit()
        try:
            rewrite = self.planner.rewrite_shot(brief, current, feedback, run_id=run_id)
            # The new prompt passes the same rules as a plan's (length, not empty).
            checked = Shot.model_validate(current.model_copy(update={"prompt": rewrite.prompt}).model_dump())
        except (LlmFailed, ValueError) as error:
            logger.warning("Rewrite failed for shot %s of run %s: %s", shot_id, run_id, error,
                           exc_info=True)
            raise PlannerUnavailable(
                "The planner could not rewrite this shot's prompt. "
                f"{explain_llm_failure(error)} Nothing was changed."
            ) from error

        change = PromptChange(
            run_id=run_id, shot_id=shot_id, feedback=feedback, old_prompt=old_prompt,
            new_prompt=checked.prompt, reason=rewrite.reason, quote=quote, source=source,
        )
        # Compare-and-set: the run and shot must still be what they were when we read them
        # (the user may have approved the shot or started finals during the slow call).
        # The no-op UPDATEs take the write lock and match only if nothing moved.
        run_unchanged = (
            update(Run).where(col(Run.id) == run_id)
            .where(col(Run.status).in_(list(run_states)))
            .values(status=Run.status)
        )
        shot_unchanged = (
            update(ShotRow).where(col(ShotRow.id) == shot_id)
            .where(col(ShotRow.status) == shot_state)
            .where(col(ShotRow.prompt) == old_prompt)
            .values(prompt=ShotRow.prompt)
        )
        if self._execute(run_unchanged) != 1 or self._execute(shot_unchanged) != 1:
            self.session.rollback()
            raise InvalidState(
                "The shot or the run changed while the new prompt was being written, so the "
                "proposal was dropped. Check the shot and try again."
            )
        # A newer proposal replaces any open one for this shot.
        self._execute(
            update(PromptChange)
            .where(col(PromptChange.shot_id) == shot_id)
            .where(col(PromptChange.status) == "proposed")
            .values(status="cancelled")
        )
        self.session.add(change)
        self.session.commit()
        self.session.refresh(change)
        return change

    def _propose_fix_for_flag(self, run_id: str, shot_id: str, reason: str) -> None:
        """A flagged draft gets a proposed fix (zero credits). Never blocks, never submits:
        any failure is logged and the shot is simply left with its flag."""
        try:
            self._propose(run_id, shot_id, reason[:FEEDBACK_MAX_CHARS], "check",
                          (RunStatus.DRAFTING, RunStatus.DRAFTS_READY))
        except Exception:
            self.session.rollback()
            logger.warning("No fix proposed for flagged shot %s of run %s", shot_id, run_id,
                           exc_info=True)

    def confirm_feedback(
        self, run_id: str, shot_id: str, change_id: str, quote: int
    ) -> Transition:
        """Apply a proposed rewrite and re-roll the shot, the way a Regenerate does.

        Refused (409, nothing changed) unless the run is DRAFTS_READY, the shot is
        reviewable, the change is the shot's latest open proposal and `quote` is exactly
        the re-roll price right now. Then, in ONE transaction of conditional UPDATEs, the
        change becomes applied, the prompt is swapped (only if it is still the old one) and
        the shot is rejected so render_drafts re-rolls it through the SpendGate and the cap.
        Only one of two racing confirms can win the first UPDATE.
        """
        run = self._get_run(run_id)
        self.session.refresh(run)
        self._require(run, (RunStatus.DRAFTS_READY,), "confirm feedback")
        shot = self._get_shot(run, shot_id)
        self.session.refresh(shot)
        change = self._get_change(shot, change_id)
        if change.status != "proposed":
            raise InvalidState(f"This change is already {change.status}.")
        latest = self.session.exec(
            select(PromptChange)
            .where(PromptChange.shot_id == shot.id, PromptChange.status == "proposed")
            .order_by(col(PromptChange.created_at).desc())
        ).first()
        if latest is None or latest.id != change.id:
            raise InvalidState("A newer proposal replaced this one.")
        if shot.status not in _FEEDBACK_SHOT_STATES:
            raise InvalidState(f"The shot is {shot.status.value}; it can't be re-rolled now.")
        current = self.reroll_quote(run, shot)
        if quote != current:
            # Show the user the price as it is now; they confirm again with that number.
            self._execute(  # only while still open: never rewrite a decided change
                update(PromptChange)
                .where(col(PromptChange.id) == change.id)
                .where(col(PromptChange.status) == "proposed")
                .values(quote=current)
            )
            self.session.commit()
            raise InvalidState(
                f"The re-roll price is now {current:,} credits, not {quote:,}. "
                "Check it and confirm again."
            )
        self.require_credits(current)
        applied = (
            update(PromptChange)
            .where(col(PromptChange.id) == change.id)
            .where(col(PromptChange.status) == "proposed")
            .values(status="applied")
        )
        new_prompt = (
            update(ShotRow)
            .where(col(ShotRow.id) == shot.id)
            .where(col(ShotRow.prompt) == change.old_prompt)
            .where(col(ShotRow.status).in_(_FEEDBACK_SHOT_STATES))
            .values(prompt=change.new_prompt)
        )
        if (
            self._execute(applied) != 1
            or self._execute(new_prompt) != 1
            or not self._reject_updates(run, shot)
        ):
            self.session.rollback()
            raise InvalidState(
                "The shot or the proposal changed meanwhile, so nothing was re-rolled."
            )
        self.session.commit()
        self.session.refresh(run)
        return Transition(run=run, changed=True)

    def cancel_feedback(self, run_id: str, shot_id: str, change_id: str) -> None:
        """Drop a proposal; the shot keeps its old prompt. Cancelling twice is fine."""
        run = self._get_run(run_id)
        shot = self._get_shot(run, shot_id)
        change = self._get_change(shot, change_id)
        cancelled = (
            update(PromptChange)
            .where(col(PromptChange.id) == change.id)
            .where(col(PromptChange.status) == "proposed")
            .values(status="cancelled")
        )
        if self._execute(cancelled) != 1:
            self.session.rollback()
            self.session.refresh(change)
            if change.status == "applied":
                raise InvalidState("This change was already applied; it can't be cancelled.")
            return
        self.session.commit()

    def _get_change(self, shot: ShotRow, change_id: str) -> PromptChange:
        change = self.session.get(PromptChange, change_id)
        if change is None or change.shot_id != shot.id:
            raise RunNotFound(f"No change with id {change_id} for shot {shot.id}")
        self.session.refresh(change)
        return change

    # ---- Anchor image ------------------------------------------------------------

    def _anchor_credits(self, run: Run) -> int:
        """What the anchor adds to the forecast: its price, or 0 for the user's own photo."""
        if run.anchor_source == "uploaded":
            return 0
        return self.catalog.cheapest_image()[2]

    def _still_credits(self) -> int:
        """What one shot picture costs, or 0 when they are turned off."""
        return self.catalog.cheapest_edit()[2] if self.settings.shot_previews else 0

    def _picture_prices(self, run: Run) -> _PicturePrices:
        """Every still a new plan is priced with: the takes to choose from, and the shots'."""
        uploaded = run.anchor_source == "uploaded"
        return {"anchor": self._anchor_credits(run),
                "takes": 1 if uploaded else self.settings.look_takes,
                "still": self._still_credits()}

    def _run_forecast(self, run: Run) -> Forecast | None:
        return Forecast.model_validate_json(run.forecast_json) if run.forecast_json else None

    def _wanted_takes(self, run: Run) -> int:
        """How many photos the approved forecast paid for, plus the one "Make another"."""
        priced = self._run_forecast(run)
        return (priced.takes if priced else 1) + int(run.anchor_regenerated)

    def _owes_takes(self, run: Run) -> bool:
        return run.brief_json is not None and run.anchor_path is None

    def _owes_stills(self, run: Run) -> bool:
        """The forecast paid for a picture per shot and the user has not accepted them yet."""
        priced = self._run_forecast(run)
        return priced is not None and priced.stills > 0 and not run.previews_accepted

    def _still_job(self, shot: ShotRow) -> Job | None:
        """The shot's newest finished picture."""
        return self.session.exec(
            select(Job)
            .where(Job.shot_id == shot.id, Job.kind == JobKind.STILL,
                   Job.state == JobState.SUCCEEDED)
            .order_by(col(Job.created_at).desc())
        ).first()

    def _still_path(self, shot: ShotRow) -> str | None:
        job = self._still_job(shot)
        return job.video_path if job else None

    def _finished_takes(self, run: Run) -> list[Job]:
        """Every photo of the main shot that was paid for and arrived, oldest first."""
        return list(self.session.exec(
            select(Job)
            .where(Job.run_id == run.id, Job.kind == JobKind.ANCHOR,
                   Job.state == JobState.SUCCEEDED)
            .order_by(col(Job.created_at))
        ).all())

    def use_uploaded_anchor(self, run_id: str, data: bytes) -> Run:
        """Replace the anchor with the user's own PNG/JPEG: free, so the forecast drops it.

        Only a PLANNED run takes an upload, since the forecast changes. The bytes are
        validated first; the file is stored under a server-chosen name in the run's media
        folder; and the new forecast is swapped in by one conditional UPDATE, so an approve
        or an edit that lands in between wins and the file is removed again.
        """
        run = self._get_run(run_id)
        self.session.refresh(run)
        if run.status != RunStatus.PLANNED or run.plan_json is None:
            raise InvalidState(
                f"An anchor photo can only be uploaded while the run is PLANNED; it is {run.status.value}"
            )
        kind = validate_upload(data, self.settings.anchor_max_upload_mb)  # raises InvalidUpload
        plan = Plan.model_validate_json(run.plan_json)
        new_forecast = forecast(plan.shots, self.catalog, run.final_resolution, run.reroll_rate,
                                run.reroll_source, anchor=0,
                                still=self._still_credits())
        folder = self.settings.media_dir / run.id
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"anchor-{uuid4().hex}.{'png' if kind == 'png' else 'jpg'}"
        dest.write_bytes(data)

        old_path = run.anchor_path if run.anchor_source == "uploaded" else None
        statement = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.PLANNED)
            .where(col(Run.forecast_json) == run.forecast_json)
            .values(anchor_path=str(dest), anchor_source="uploaded", anchor_accepted=True,
                    forecast_json=new_forecast.model_dump_json())
        )
        if self._execute(statement) != 1:
            self.session.rollback()
            dest.unlink(missing_ok=True)
            self.session.refresh(run)
            raise InvalidState(
                "The run changed while the photo was uploaded, so nothing was saved. "
                "Check the numbers and upload again."
            )
        self.session.commit()
        if old_path is not None:
            Path(old_path).unlink(missing_ok=True)
        self.session.refresh(run)
        return run

    def render_anchor(self, run_id: str) -> bool:
        """Make the anchor image through the gate unless the run already has one.

        True when the run has its anchor. False when the run paused for budget or failed
        (and so renders nothing more), or is not DRAFTING.
        """
        return self._ensure_anchor(self._get_run(run_id))

    def _ensure_anchor(self, run: Run) -> bool:
        """True when the run has its anchor. Saving a generated anchor and the move to
        ANCHOR_READY are ONE conditional UPDATE, so a crash can never leave an unaccepted
        anchor in DRAFTING, in the fresh and the adopted path alike."""
        self.session.refresh(run)  # a regenerate in another request may have cleared it
        if run.status != RunStatus.DRAFTING:
            return False
        if run.anchor_path is not None:
            return True
        wanted = self._wanted_takes(run)
        if len(self._finished_takes(run)) >= wanted:
            # Paid for but never saved on the run (a crash in between): reuse, don't rebuy.
            return self._save_anchor(run)

        # Claim before submitting (like a shot committing DRAFTING first): a second pass
        # finds the claim and buys nothing.
        claim = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.DRAFTING)
            .where(col(Run.anchor_path).is_(None))
            .where(col(Run.anchor_claimed).is_(False))
            .values(anchor_claimed=True)
        )
        if self._execute(claim) != 1:
            self.session.rollback()
            self.session.refresh(run)
            return False
        self.session.commit()

        brief = Brief.model_validate_json(run.brief_json) if run.brief_json else None
        model, size, _ = self.catalog.cheapest_image()
        attempt = RenderAttempt(job=None, outcome_unknown=False)
        # A take whose outcome is unknown may still be charged, so it counts as bought.
        bought = len(self._anchor_jobs(run, (JobState.SUCCEEDED, *HOLDING_STATES)))
        for take in range(bought, wanted):
            spec = JobSpec(shot_id=ANCHOR_SHOT_ID, kind=JobKind.ANCHOR, model=model,
                           resolution=size, seconds=0,
                           prompt=anchor_prompt(brief, run.idea, take if wanted > 1 else None))
            try:
                attempt = self._submit_and_wait(run, spec)
            except (BudgetExceeded, BudgetFrozen) as error:
                run.anchor_claimed = False  # nothing was bought; a resume may try again
                self._pause(run, error, RunStatus.DRAFTING)
                return False
        # One photo is enough to go on: a take that failed cost nothing, or is still held.
        if self._finished_takes(run):
            return self._save_anchor(run)
        run.status = RunStatus.FAILED
        run.pause_reason = (
            "The anchor image did not finish and its outcome is unknown, so the run stopped. "
            "Its credits stay held until the provider settles it."
            if attempt.outcome_unknown
            else "The anchor image could not be made, so the run stopped. No credits were spent."
        )
        self.session.commit()
        return False

    def _save_anchor(self, run: Run) -> bool:
        """Stop at the checkpoint with a photo already chosen, in one UPDATE: the first one,
        or the newest after "Make another". The user may pick a different one."""
        takes = self._finished_takes(run)
        path = takes[-1 if run.anchor_regenerated else 0].video_path
        statement = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.DRAFTING)
            .where(col(Run.anchor_path).is_(None))
            .values(anchor_path=path, status=RunStatus.ANCHOR_READY)
        )
        saved = self._execute(statement) == 1
        self.session.commit()
        self.session.refresh(run)
        return saved or run.anchor_path is not None

    def _anchor_jobs(self, run: Run, states: Sequence[JobState]) -> list[Job]:
        return list(self.session.exec(
            select(Job).where(Job.run_id == run.id, Job.kind == JobKind.ANCHOR,
                              col(Job.state).in_(states))
        ).all())

    def regenerate_anchor(self, run_id: str) -> Transition:
        """Make one more anchor, once, and only at the checkpoint (ANCHOR_READY). The
        earlier ones stay, so the user can still go back to them.

        This only clears the anchor, spends the one regenerate and puts the run back to
        DRAFTING with no anchor (one conditional UPDATE); the caller schedules render_drafts,
        which pays for the new image through the gate like any job and stops in
        ANCHOR_READY again. A budget pause there resumes to this same step.
        """
        run = self._get_run(run_id)
        self.session.refresh(run)
        if run.status == RunStatus.ANCHOR_READY:
            self.require_credits(self.catalog.cheapest_image()[2])
        statement = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.ANCHOR_READY)
            .where(col(Run.anchor_source) == "generated")
            .where(col(Run.anchor_path).is_not(None))
            .where(col(Run.anchor_regenerated).is_(False))
            .values(anchor_path=None, anchor_regenerated=True, anchor_claimed=False,
                    anchor_accepted=False, status=RunStatus.DRAFTING)
        )
        if self._execute(statement) != 1:
            self.session.rollback()
            self.session.refresh(run)
            raise InvalidState(self._why_no_regenerate(run))
        self.session.commit()
        self.session.refresh(run)
        return Transition(run, True)

    def accept_anchor(self, run_id: str, take_id: str | None = None) -> Transition:
        """ANCHOR_READY -> DRAFTING: the user picked the look, so the shots may be made from it.

        `take_id` is the photo the user picked; without it, the one already chosen stays.

        Idempotent like approve: once the run is past the checkpoint a repeat changes
        nothing. Before the anchor exists (or while it is being remade) it is refused.
        """
        run = self._get_run(run_id)
        self.session.refresh(run)
        if run.status in (RunStatus.PREVIEWS_READY, RunStatus.DRAFTS_READY, RunStatus.FINALIZING,
                          RunStatus.FINAL_READY) or (
            run.status == RunStatus.DRAFTING and run.anchor_accepted
        ):
            return Transition(run, False)  # already accepted: a repeat does nothing
        if run.status != RunStatus.ANCHOR_READY:
            raise InvalidState(
                f"The anchor image can only be accepted once it is made; the run is "
                f"{run.status.value}"
            )
        path = run.anchor_path
        if take_id is not None:
            path = next((job.video_path for job in self._finished_takes(run) if job.id == take_id),
                        None)
            if path is None:
                raise InvalidState("That photo is not one of this run's; reload and pick again.")
        changed = self._transition(
            run_id, RunStatus.ANCHOR_READY, status=RunStatus.DRAFTING, anchor_accepted=True,
            anchor_path=path,
        )
        self.session.refresh(run)
        if not changed and run.status == RunStatus.ANCHOR_READY:
            raise InvalidState("The run changed while the anchor was accepted; reload and try again.")
        return Transition(run, changed)

    # ---- Shot pictures -----------------------------------------------------------

    def _render_stills(self, run: Run) -> None:
        """Buy the pictures still owed, then stop at PREVIEWS_READY for the user's OK.

        One failing never stops the others: that shot's clip starts from the chosen look.
        """
        model, size, _ = self.catalog.cheapest_edit()
        for shot in self._shots(run.id):
            if shot.still_done:
                continue
            shot.still_done = True  # committed before submitting, so it is never bought twice
            self.session.commit()
            spec = JobSpec(shot_id=shot.id, kind=JobKind.STILL, model=model, resolution=size,
                           seconds=0, prompt=still_prompt(shot.prompt), image_path=run.anchor_path)
            try:
                self._submit_and_wait(run, spec)
            except (BudgetExceeded, BudgetFrozen) as error:
                shot.still_done = False
                self._pause(run, error, RunStatus.DRAFTING)
                return
        self._transition(run.id, RunStatus.DRAFTING, status=RunStatus.PREVIEWS_READY)
        self.session.refresh(run)

    def redo_still(self, run_id: str, shot_id: str) -> Transition:
        """Make one shot's picture again (priced on its button, bought through the gate)."""
        run = self._get_run(run_id)
        shot = self._get_shot(run, shot_id)
        self.require_credits(self.catalog.cheapest_edit()[2])
        if not self._transition(run_id, RunStatus.PREVIEWS_READY, status=RunStatus.DRAFTING):
            self.session.refresh(run)
            raise InvalidState(
                "A picture can only be made again while the pictures wait for your OK; the run "
                f"is {run.status.value}"
            )
        shot.still_done = False
        self.session.commit()
        self.session.refresh(run)
        return Transition(run, True)

    def accept_previews(self, run_id: str) -> Transition:
        """PREVIEWS_READY -> DRAFTING: only now are clips bought. A repeat changes nothing."""
        run = self._get_run(run_id)
        self.session.refresh(run)
        if run.previews_accepted:
            return Transition(run, False)
        if run.status == RunStatus.PREVIEWS_READY and run.forecast_json:
            planned = Forecast.model_validate_json(run.forecast_json)
            self.require_credits(planned.drafts + planned.finals)
        changed = self._transition(
            run_id, RunStatus.PREVIEWS_READY, status=RunStatus.DRAFTING, previews_accepted=True
        )
        self.session.refresh(run)
        if not changed and not run.previews_accepted:
            raise InvalidState(
                f"The pictures can only be accepted once they are made; the run is {run.status.value}"
            )
        return Transition(run, changed)

    @staticmethod
    def _why_no_regenerate(run: Run) -> str:
        if run.anchor_source == "uploaded":
            return "Your own photo can't be regenerated; upload another before approving."
        if run.anchor_regenerated:
            return "The anchor image can be regenerated once, and that was already used."
        if run.status == RunStatus.DRAFTING and run.anchor_path is None:
            return "The anchor image has not been made yet."
        return "The anchor image can only be regenerated while it waits for your OK."

    def raise_budget(self, run_id: str, new_budget: int, confirm: bool) -> Transition:
        """Raise the budget mid-run (confirmed and logged, spec F6); resume a paused run.

        changed is True only for the call that resumed the run (PAUSED_BUDGET -> the
        state it paused from): that call, and only that one, restarts the render.
        """
        if not confirm:
            raise ConfirmationRequired()
        run = self._get_run(run_id)
        return Transition(run, self._raise_cap(run, new_budget, _IN_PROGRESS, "Raised mid-run, confirmed"))

    def _raise_cap(
        self, run: Run, new_budget: int, allowed: Sequence[RunStatus], reason: str
    ) -> bool:
        """The raise itself, for a new cap the user confirmed. True if it resumed the run."""
        # Under the gate's per-run lock, so no reservation is checked against the budget
        # while we change it, and two raises are applied one after the other.
        with self.gate.run_lock(run.id):
            # ledger_for refreshes the run, so every check below sees the latest budget,
            # status and overrun, not values from when this object was loaded.
            ledger = self.gate.ledger_for(self.session, run)
            self._require(run, allowed, "raise the budget")
            if run.overrun > 0:
                raise InvalidState(
                    "Spending is frozen because the provider charged more than it quoted; "
                    "the budget cannot be raised for this run."
                )
            if new_budget <= run.budget:
                raise InvalidSettings(
                    f"A raise must be higher than the current budget of {run.budget:,} credits."
                )
            try:
                ledger.set_budget(new_budget)
            except ValueError as error:
                raise InvalidSettings(str(error)) from error

            # Compare-and-set, as a second guard behind the lock: the write only matches
            # if the budget is still lower, nothing froze spending and the run is still
            # in progress. So a raise can never lower the budget or unfreeze a run.
            old_budget = run.budget
            statement = (
                update(Run)
                .where(col(Run.id) == run.id)
                .where(col(Run.budget) < new_budget)
                .where(col(Run.overrun) == 0)
                .where(col(Run.status).in_(allowed))
                .values(budget=new_budget)
            )
            if self._execute(statement) != 1:
                self.session.rollback()
                raise InvalidState(
                    "The run changed while the budget was being raised; reload and try again."
                )
            self.session.add(BudgetChange(run_id=run.id, old_budget=old_budget,
                                          new_budget=new_budget,
                                          reason=reason))
            resumed = False
            if run.status == RunStatus.PAUSED_BUDGET and run.paused_from is not None:
                resumed = self._transition(
                    run.id, RunStatus.PAUSED_BUDGET, status=RunStatus(run.paused_from),
                    paused_from=None, pause_needed=None, pause_reason=None,
                )
            self.session.commit()
        self.session.refresh(run)
        return resumed

    # ---- Final screen ------------------------------------------------------------

    def finalize(self, run_id: str) -> Transition:
        """DRAFTS_READY -> FINALIZING once every shot is approved. Repeating it changes nothing."""
        run = self._get_run(run_id)
        self.session.refresh(run)  # this session may hold an old copy of the run
        already_finalizing = run.status == RunStatus.FINALIZING
        if not already_finalizing:
            self._require(run, (RunStatus.DRAFTS_READY,), "finalize")
            if any(shot.status != ShotStatus.APPROVED for shot in self._shots(run.id)):
                raise InvalidState("Every shot must be APPROVED before finalizing")
            if run.forecast_json:
                self.require_credits(Forecast.model_validate_json(run.forecast_json).finalize_cost)
        # A repeat click (already FINALIZING) matches no row, so changed is False.
        changed = self._transition(run_id, RunStatus.DRAFTS_READY, status=RunStatus.FINALIZING)
        self.session.refresh(run)
        lost_race = not changed and not already_finalizing
        if lost_race and run.status != RunStatus.FINALIZING:
            # Another request moved the run elsewhere between our read and our write.
            self._require(run, (RunStatus.DRAFTS_READY,), "finalize")
        return Transition(run, changed)

    def render_finals(self, run_id: str) -> None:
        """Render finals for drafted shots, reuse direct shots' renders, then assemble.

        A final that surely failed is retried once for that shot only (spec F9); failing
        twice fails the shot and the run. A final whose outcome is unknown (timeout,
        ambiguous submit error) is never retried, since the provider may still charge
        for it: the shot and run fail at once. Does nothing unless the run is FINALIZING.
        """
        run = self._get_run(run_id)
        if run.status != RunStatus.FINALIZING:
            return
        for shot in self._shots(run.id):
            if shot.status == ShotStatus.FINAL_READY:
                continue  # done before a budget pause
            if shot.policy == "direct":
                # Its approved review render already is the full-quality final.
                shot.status = ShotStatus.FINAL_READY
                self.session.commit()
                continue

            shot.status = ShotStatus.FINALIZING
            self.session.commit()
            attempt = RenderAttempt(job=None, outcome_unknown=False)
            for _ in range(FINAL_TRIES):
                try:
                    attempt = self._render(run, shot, JobKind.FINAL, run.final_resolution)
                except (BudgetExceeded, BudgetFrozen) as error:
                    shot.status = ShotStatus.APPROVED
                    self._pause(run, error, RunStatus.FINALIZING)
                    return
                # Retry only a try that surely failed; an unknown one may still charge.
                if attempt.succeeded or attempt.outcome_unknown:
                    break

            job = attempt.job
            if job is None or not attempt.succeeded:
                shot.status = ShotStatus.FAILED
                run.status = RunStatus.FAILED
                if attempt.outcome_unknown:
                    run.pause_reason = (
                        f"Shot {shot.index + 1}'s final render did not finish and its outcome "
                        "is unknown, so the run stopped. Its credits stay held until the "
                        "provider settles it."
                    )
                else:
                    run.pause_reason = (
                        f"Shot {shot.index + 1}'s final render failed twice, so the run stopped."
                    )
                self.session.commit()
                return
            shot.final_job_id = job.id
            shot.status = ShotStatus.FINAL_READY
            self.session.commit()

        self._assemble(run)

    # ---- helpers -----------------------------------------------------------------

    def _transition(
        self,
        run_id: str,
        expected: RunStatus,
        where: Sequence[ColumnElement[bool]] = (),
        **values: object,
    ) -> bool:
        """Move the run out of `expected` in one conditional UPDATE; True if THIS call did.

        UPDATE run SET ... WHERE id = :id AND status = :expected [AND where...]. The
        database applies it atomically, so when two requests race only one sees
        rowcount == 1. Reading the status first and then writing would let both see
        `expected` and both win. `where` adds more conditions, e.g. "the budget is still
        the one the user approved".
        """
        statement = (
            update(Run)
            .where(col(Run.id) == run_id)
            .where(col(Run.status) == expected)
            .where(*where)
            .values(**values)
        )
        changed = self._execute(statement) == 1
        self.session.commit()
        return changed

    def _execute(self, statement: Update) -> int:
        """Run one UPDATE in this session's transaction; return how many rows it matched."""
        self.session.flush()  # write this call's pending changes first, same transaction
        result = self.session.connection().execute(statement)
        assert isinstance(result, CursorResult)
        return result.rowcount

    def _render(self, run: Run, shot: ShotRow, kind: JobKind, resolution: str) -> RenderAttempt:
        """Submit one render through the gate and wait for it to finish.

        On ProviderRejected the gate has marked the job FAILED and released its credits,
        so the outcome is known. On any other submit error it keeps them held: outcome
        unknown. A submitted job that is still not SUCCEEDED/FAILED after waiting is
        unknown too. BudgetExceeded / BudgetFrozen propagate so the caller can pause
        the run, and UnvalidatedPlan / UnapprovedRun propagate as the bugs they are.
        """
        spec = JobSpec(shot_id=shot.id, kind=kind, model=shot.model, resolution=resolution,
                       seconds=shot.seconds, prompt=shot.prompt,
                       image_path=self._still_path(shot) or run.anchor_path)
        return self._submit_and_wait(run, spec)

    def _submit_and_wait(self, run: Run, spec: JobSpec) -> RenderAttempt:
        """The gate submit and the wait, for any job: a clip or the anchor image."""
        kind, shot_id = spec.kind, spec.shot_id
        try:
            job = self.gate.submit(self.session, run, spec)
        except (BudgetExceeded, BudgetFrozen, UnvalidatedPlan, UnapprovedRun):
            raise
        except ProviderRejected as error:
            logger.warning("Provider rejected %s render for shot %s: %s", kind.value, shot_id, error)
            return RenderAttempt(job=None, outcome_unknown=False)
        except Exception as error:  # noqa: BLE001 - any other submit error fails only this job
            logger.warning("Submit outcome unknown for %s render of shot %s (credits held): %r",
                           kind.value, shot_id, error)
            return RenderAttempt(job=None, outcome_unknown=True)
        job = self._wait_for(job)
        finished = job.state in (JobState.SUCCEEDED, JobState.FAILED)
        if job.state == JobState.FAILED:
            logger.warning("Render job %s for shot %s failed: %s", job.id, shot_id, job.error)
        return RenderAttempt(job=job, outcome_unknown=not finished)

    def _wait_for(self, job: Job) -> Job:
        """Poll via the gate until the job ends or MAX_WAIT_SECONDS pass.

        A poll or download error is treated like a timeout: outcome unknown, so the job
        stays SUBMITTED and its credits stay held until someone resolves it.
        """
        deadline = time.monotonic() + MAX_WAIT_SECONDS
        while True:
            try:
                job = self.gate.complete(self.session, job, self.settings.media_dir)
            except Exception as error:  # noqa: BLE001 - outcome unknown; credits stay held
                self.session.rollback()
                logger.warning("Polling job %s for shot %s failed (credits held): %r",
                               job.id, job.shot_id, error)
                return job
            if job.state in (JobState.SUCCEEDED, JobState.FAILED):
                return job
            if time.monotonic() >= deadline:
                logger.warning("Gave up waiting for job %s for shot %s after %.0f s (credits held)",
                               job.id, job.shot_id, MAX_WAIT_SECONDS)
                return job
            time.sleep(self.poll_interval)

    def _pause(self, run: Run, error: BudgetExceeded | BudgetFrozen, interrupted: RunStatus) -> None:
        """Stop and ask the user (spec F6): never overspend, never fail silently."""
        run.status = RunStatus.PAUSED_BUDGET
        run.paused_from = interrupted.value
        if isinstance(error, BudgetExceeded):
            run.pause_needed = error.needed
            run.pause_reason = (
                f"Next render needs {error.needed:,} credits but only "
                f"{error.available:,} remain in the budget."
            )
        else:
            run.pause_needed = None
            run.pause_reason = (
                "The provider charged more than it quoted, so spending is frozen for this run."
            )
        self.session.commit()

    def _run_checks(self, shot: ShotRow, job: Job) -> str | None:
        """Run the automatic draft checks and store the outcome on the shot.

        Returns why the shot was flagged (words for a proposed fix), or None.

        A check only reports: it never blocks, spends or re-renders. Whatever goes wrong
        inside one is logged, and the shot stays DRAFT_READY and approvable.
        """
        if job.video_path is None:
            return None
        # No write may be pending while the checks run: ffmpeg and the vision call take
        # seconds, and an open write transaction would lock SQLite for every other writer,
        # including the checker's own LlmCall log. Read what we need, end the transaction,
        # check, then write the verdict in a short transaction of its own.
        details: str | None = None
        reason: str | None = None
        try:
            run = self.session.get(Run, shot.run_id)
            checks = list(self.checks)
            if self.check_factory is not None and run is not None:
                checks.extend(self.check_factory(run))
            self.session.commit()  # nothing pending; releases any lock before slow work
            for draft_check in checks:
                result = draft_check.check(shot, Path(job.video_path))
                if result.details_json is not None:
                    details = result.details_json
                if result.flagged and result.reason:
                    reason = result.reason
        except Exception:
            logger.exception("Draft check failed for shot %s; leaving it unchecked", shot.id)
        shot.check_json = details
        self.session.commit()
        return reason

    def _mark_drafts_ready_if_done(self, run: Run) -> None:
        """DRAFTING -> DRAFTS_READY once no shot still owes a review render.

        A FAILED shot doesn't block this: the user then sees it and can Regenerate it
        (reject_shot), while finalize still refuses until every shot is APPROVED.
        """
        if run.status != RunStatus.DRAFTING:
            return
        if not any(shot.status in _STILL_RENDERING for shot in self._shots(run.id)):
            run.status = RunStatus.DRAFTS_READY
            self.session.commit()

    def _assemble(self, run: Run) -> None:
        """Join every shot's final clip in index order, then save the final tally."""
        clips: list[Path] = []
        for shot in self._shots(run.id):
            job = self.session.get(Job, shot.final_job_id) if shot.final_job_id else None
            if job is None or job.video_path is None:
                run.status = RunStatus.FAILED
                run.pause_reason = f"Shot {shot.index + 1} has no final video to assemble."
                self.session.commit()
                return
            clips.append(Path(job.video_path))

        dest = self.settings.media_dir / run.id / "final.mp4"
        try:
            assemble(clips, dest, run.final_resolution)
        except (RuntimeError, ValueError) as error:
            run.status = RunStatus.FAILED
            run.pause_reason = f"Joining the clips into one video failed: {error}"
            self.session.commit()
            return
        run.video_path = str(dest)
        run.status = RunStatus.FINAL_READY
        # Flushed, not committed: tally() refreshes the run, and must see FINAL_READY to
        # report actual savings. One commit then saves status and tally together, so no
        # reader ever sees a FINAL_READY run without its tally.
        self.session.flush()
        run.tally_json = tally(self.session, run, self.gate).model_dump_json()
        self.session.commit()

    def _check_budget(self, run: Run, new_budget: int) -> None:
        """Apply the ledger's set_budget rules (>= 1, not below spent + reserved)."""
        ledger = self.gate.ledger_for(self.session, run)
        try:
            ledger.set_budget(new_budget)
        except ValueError as error:
            raise InvalidSettings(str(error)) from error

    def _copy_policies(self, run_id: str, run_forecast: Forecast) -> None:
        by_index = {shot_forecast.index: shot_forecast for shot_forecast in run_forecast.shots}
        for shot in self._shots(run_id):
            shot.policy = by_index[shot.index].policy
            shot.policy_reason = by_index[shot.index].reason

    def _get_run(self, run_id: str) -> Run:
        run = self.session.get(Run, run_id)
        if run is None:
            raise RunNotFound(f"No run with id {run_id}")
        return run

    def _get_shot(self, run: Run, shot_id: str) -> ShotRow:
        shot = self.session.get(ShotRow, shot_id)
        if shot is None or shot.run_id != run.id:
            raise RunNotFound(f"No shot with id {shot_id} in run {run.id}")
        return shot

    def _shots(self, run_id: str) -> list[ShotRow]:
        rows = self.session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
        return sorted(rows, key=lambda shot: shot.index)

    @staticmethod
    def _require(run: Run, allowed: Sequence[RunStatus], action: str) -> None:
        if run.status not in allowed:
            names = " or ".join(status.value for status in allowed)
            raise InvalidState(f"To {action} the run must be {names}; it is {run.status.value}")
