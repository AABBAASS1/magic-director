"""Database tables for a run: the run itself, its shots, the provider jobs and budget edits.

Enum values equal their names ("DRAFTING") because the frontend compares status strings.
JSON blobs (plan, forecast) are stored as plain text; services parse them.
"""

from datetime import UTC, datetime
from enum import Enum
from uuid import uuid4

from sqlmodel import Field, SQLModel

# Re-exported: the Job table stores it, and callers import it from here.
from app.job_kind import JobKind as JobKind


class RunStatus(str, Enum):
    COMING_SOON = "COMING_SOON"
    PLANNED = "PLANNED"
    DRAFTING = "DRAFTING"
    # The anchor image is made and the user has not yet accepted it; no draft is bought.
    ANCHOR_READY = "ANCHOR_READY"
    # Every shot has its picture and the user has not yet accepted them; no draft is bought.
    PREVIEWS_READY = "PREVIEWS_READY"
    DRAFTS_READY = "DRAFTS_READY"
    FINALIZING = "FINALIZING"
    FINAL_READY = "FINAL_READY"
    PAUSED_BUDGET = "PAUSED_BUDGET"
    FAILED = "FAILED"


class ShotStatus(str, Enum):
    PENDING = "PENDING"
    DRAFTING = "DRAFTING"
    DRAFT_READY = "DRAFT_READY"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    FINALIZING = "FINALIZING"
    FINAL_READY = "FINAL_READY"
    FAILED = "FAILED"


class JobState(str, Enum):
    RESERVED = "RESERVED"
    # Being sent to the provider right now; if we crash here, the provider may have it.
    SUBMITTING = "SUBMITTING"
    SUBMITTED = "SUBMITTED"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


def new_id() -> str:
    return uuid4().hex


def utc_now() -> datetime:
    return datetime.now(UTC)


class Run(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    idea: str
    preset: str | None = None
    status: RunStatus
    coming_soon_suggestion: str | None = None
    plan_json: str | None = None
    plan_validated_at: datetime | None = None
    budget: int
    final_resolution: str
    reroll_rate: float
    reroll_source: str
    forecast_json: str | None = None
    overrun: int = 0
    pause_needed: int | None = None
    pause_reason: str | None = None
    # The status a budget pause interrupted (DRAFTING or FINALIZING), so raising the
    # budget can send the run back to where it was.
    paused_from: str | None = None
    video_path: str | None = None
    approved_at: datetime | None = None
    # The final Tally as JSON, saved when the run reaches FINAL_READY (spec F12).
    tally_json: str | None = None
    # The editable Brief as JSON; None on runs made before Phase 2 and on COMING_SOON runs.
    brief_json: str | None = None
    # The anchor image every shot renders from. anchor_source "generated" is made through
    # the gate (5 credits); "uploaded" is the user's photo (free). The string default is
    # a plain literal so databases made before the anchor can add the column.
    anchor_path: str | None = None
    anchor_source: str = "generated"
    # True once the user spent their one regenerate.
    anchor_regenerated: bool = False
    # The user's accept, as a durable fact. True for an uploaded photo (the user chose it) and
    # once accept_anchor ran; render_drafts buys nothing until it is True. Default False, so
    # a database made before this column can never buy drafts for an anchor nobody accepted.
    anchor_accepted: bool = False
    # An anchor purchase is in flight: set by one conditional UPDATE before submitting, so a
    # second pass finds it and buys nothing. Cleared on a budget pause, a regenerate, a restart.
    anchor_claimed: bool = False
    # The user looked at the shot pictures and asked for the clips.
    previews_accepted: bool = False
    # Which version of the finished video is shown (Cut.id); video_path is that version's
    # file. None until the user changes the finished video for the first time.
    current_cut_id: str | None = None


class ShotRow(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = Field(foreign_key="run.id", index=True)
    index: int
    description: str
    prompt: str
    model: str
    seconds: int
    status: ShotStatus
    policy: str = "draft"
    policy_reason: str = ""
    # Counts every review render: a draft, or the full render of a skipped shot.
    draft_attempts: int = 0
    # The shot's picture was bought or tried; set before submitting, so it is never bought
    # twice. The picture itself is the shot's newest finished STILL job.
    still_done: bool = False
    draft_job_id: str | None = None
    final_job_id: str | None = None
    # Brief must_show ids this shot covers, as a JSON list; "[]" on Phase 1 rows.
    covers_json: str = "[]"
    # The latest on-brief check as JSON (app.checks.brief_check.StoredCheck); None until a
    # draft has been checked and on Phase 1 rows.
    check_json: str | None = None


class Job(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = Field(foreign_key="run.id", index=True)
    shot_id: str = Field(foreign_key="shotrow.id")
    kind: JobKind
    model: str
    resolution: str
    seconds: int
    prompt: str
    quote: int
    charged: int | None = None
    state: JobState
    provider_job_id: str | None = None
    video_path: str | None = None
    error: str | None = None
    # When it succeeded: how long jobs take here feeds the progress estimate.
    finished_at: datetime | None = None


class BudgetChange(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = Field(foreign_key="run.id", index=True)
    old_budget: int
    new_budget: int
    reason: str


class LlmCall(SQLModel, table=True):
    """One LLM attempt. Costs are US dollars and never mix with Magic Hour credits."""

    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str | None = Field(default=None, index=True)
    purpose: str  # route|brief|plan|rewrite|fix|vision
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    valid: bool
    is_fallback: bool = False
    error: str | None = None
    # How long the answer took: feeds the planning progress estimate.
    seconds: float | None = None


class PromptChange(SQLModel, table=True):
    """One proposed rewrite of a shot's prompt, from the user's feedback or an on-brief flag.

    status: proposed (waiting for the user) -> applied (the user confirmed and the shot was
    re-rolled) or cancelled (the user said no, or a newer proposal replaced it). Nothing is
    ever submitted for a proposal; only the user's confirm re-rolls, through the SpendGate.
    """

    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = Field(foreign_key="run.id", index=True)
    shot_id: str = Field(foreign_key="shotrow.id", index=True)
    feedback: str
    old_prompt: str
    new_prompt: str
    reason: str = ""
    # The re-roll price (credits) the user was shown; a confirm must send the same number.
    quote: int
    status: str = "proposed"  # proposed | applied | cancelled
    source: str = "user"  # user | check


class Cut(SQLModel, table=True):
    """One version of the finished video. Never changed or overwritten once it exists, so
    going back to it is free."""

    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = Field(foreign_key="run.id", index=True)
    # 1 is the video as it first finished.
    number: int
    # What the user asked for; "Original" for number 1.
    note: str
    video_path: str
    # A JSON list of app.runs.final_edits.CutClip, in shot order.
    clips_json: str


class FinalEdit(SQLModel, table=True):
    """One change typed on the Final screen.

    status: proposed (a remake waiting for the user to press its price) -> rendering -> done
    or failed; cancelled (the user said no, or something newer replaced it); refused (the app
    can't do it). A look change is done at once.
    """

    id: str = Field(default_factory=new_id, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = Field(foreign_key="run.id", index=True)
    request: str
    # The shot the user pressed; None for the whole video.
    shot_id: str | None = None
    status: str
    # The version it was asked about; another one on screen makes the proposal stale.
    base_cut_id: str | None = None
    # A JSON list of app.runs.final_edits.EditStep: what a remake buys.
    steps_json: str = "[]"
    # The price shown to the user, all steps together.
    quote: int = 0
    # Credits the account had when this was priced; None when unknown or unlimited.
    balance: int | None = None
    # When the user pressed the price: its jobs are the run's jobs from then on.
    started_at: datetime | None = None
    # For the user: why it was refused, or which shots kept their old clip.
    message: str | None = None
