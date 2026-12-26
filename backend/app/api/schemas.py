"""Request and response models for the /api/runs routes.

Validation lives here, in the types, so a bad request is refused (422) before any
service code runs: no planner call, no Run row, no spend.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictBool, StringConstraints

from app.forecast.forecast import Forecast
from app.planning.schema import Brief
from app.runs.tally import Tally

# Strip first, then length-check, so "   " counts as empty.
Idea = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
# strict=True: 12.5 and "12" are refused instead of silently coerced to an int.
# le: a sane ceiling far above any real run, so a huge number is a 422, not a database
# overflow (500).
MAX_BUDGET = 10_000_000
Budget = Annotated[int, Field(strict=True, ge=1, le=MAX_BUDGET)]


class CreateRun(BaseModel):
    idea: Idea
    # Chosen by the client, so it can ask how the planning goes while it waits.
    id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None = None
    preset: str | None = Field(default=None, max_length=100)


class PlanSettings(BaseModel):
    budget: Budget | None = None
    final_resolution: Literal["480p", "720p", "1080p"] | None = None


class AcceptAnchor(BaseModel):
    """Which photo the user picked; leaving it out keeps the one already chosen."""

    take_id: str | None = None


class PlanningOut(BaseModel):
    # An estimate: finished steps, plus time spent against the usual time.
    percent: int


class ApproveRun(BaseModel):
    """The numbers the user saw when they clicked Approve. The run starts only if they
    still match the run, so nobody approves a budget or forecast they never saw."""

    budget: Budget
    forecast_total: Annotated[int, Field(strict=True, ge=0)]


class RaiseBudget(BaseModel):
    budget: Budget
    # Strict: only JSON true/false. "true", 1 or "yes" must not count as consent to spend more.
    confirm: StrictBool


class ItemVerdictOut(BaseModel):
    id: str
    state: Literal["seen", "missing", "unclear"]
    note: str


class BriefVerdictOut(BaseModel):
    """The on-brief check of a shot's latest draft. A flag only proposes; it never blocks."""

    flagged: bool
    # "On brief", "Logo missing" or "Not checked".
    label: str
    score: float | None
    items: list[ItemVerdictOut]
    avoid_seen: list[ItemVerdictOut]
    # Something that could not exist as shown; None when nothing looked wrong.
    broken: str | None = None


# Feedback is the user's data: stored as given (after trimming), 1 to 500 characters.
Feedback = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class FeedbackIn(BaseModel):
    feedback: Feedback


class ConfirmFeedback(BaseModel):
    # The re-roll price the user was shown; strict so "12" or 12.5 is a 422.
    quote: Annotated[int, Field(strict=True, ge=0)]


class PromptChangeOut(BaseModel):
    """One rewrite of a shot's prompt: proposed, then applied or cancelled."""

    id: str
    shot_id: str
    created_at: datetime
    feedback: str
    old_prompt: str
    new_prompt: str
    reason: str
    # Credits the re-roll costs if the user confirms.
    quote: int
    status: Literal["proposed", "applied", "cancelled"]
    source: Literal["user", "check"]


class ShotOut(BaseModel):
    id: str
    index: int
    description: str
    prompt: str
    model: str
    model_reason: str
    seconds: int
    status: str
    policy: str
    policy_reason: str
    draft_attempts: int
    # Brief must_show ids this shot covers.
    covers: list[str]
    # Latest review render: a draft, or the full render of a shot that skipped drafting.
    draft_url: str | None
    # The picture the shot's clip starts from; None when it has none of its own.
    still_url: str | None = None
    final_url: str | None
    # Seconds into the finished video where this shot begins; None until it is finished.
    starts_at: float | None = None
    # Deleted from the version on screen; its credits were still spent.
    removed: bool = False
    # Credits really charged for this shot (drafts, re-rolls and its final): the receipt.
    spent: int
    # The same charges as count × unit price, in render order: "2 × 192 + 1 × 720 = 1,104".
    spent_formula: str
    # None until a draft has been checked (and on runs made before Phase 2).
    check: BriefVerdictOut | None = None
    # How often it was bought again after the video was finished.
    remakes: int = 0
    # The rewrite waiting for the user's confirm, if any (from feedback or from a flag).
    proposal: PromptChangeOut | None = None
    # Applied and cancelled rewrites, newest first: what changed and why (spec F15).
    history: list[PromptChangeOut] = Field(default_factory=list)


class PauseOut(BaseModel):
    # None when the pause is a frozen ledger rather than a shortfall.
    needed: int | None
    reason: str
    # Which step was interrupted, so each screen can name it.
    stage: Literal["drafts", "full_quality"]
    # The two raise choices (see app.runs.tally.RaiseOptions); None when frozen.
    to_finish: int | None
    cover_next_budget: int | None
    cover_rest_budget: int | None


class TakeOut(BaseModel):
    """One photo of the main shot the user can pick."""

    id: str
    url: str


class ProgressOut(BaseModel):
    """The work going on now. `percent` is an estimate; `done` of `total` is a count."""

    percent: int
    done: int
    total: int
    making: Literal["looks", "pictures", "clips", "final", "edit"]


class CutOut(BaseModel):
    """One version of the finished video."""

    id: str
    number: int
    # What was asked for; "Original" for the first.
    note: str
    current: bool


class EditShotOut(BaseModel):
    """One shot a proposed remake would buy."""

    shot_id: str
    number: int
    prompt: str
    # What changes in the opening picture first; None when it stays.
    picture: str | None
    price: int


class EditOut(BaseModel):
    """The newest typed change to the finished video."""

    id: str
    status: Literal["proposed", "rendering", "done", "failed", "refused"]
    request: str
    shots: list[EditShotOut]
    quote: int
    # The cap the user has to agree to first; None when the price fits.
    new_cap: int | None
    # Credits the account had when this was priced; None when unknown or unlimited.
    balance: int | None = None
    message: str | None


class EditRequest(BaseModel):
    request: Feedback
    # None lets the words decide which shots change.
    shot_id: str | None = None
    # The shot the player is on, a hint for words like "this".
    on_screen: str | None = None


class ConfirmEdit(BaseModel):
    """The numbers on the button the user pressed, and the prompts as they edited them."""

    quote: Annotated[int, Field(strict=True, ge=0)]
    new_cap: Budget | None = None
    prompts: dict[str, Annotated[str, StringConstraints(max_length=1000)]] = Field(
        default_factory=dict, max_length=12)


class RunOut(BaseModel):
    id: str
    status: str
    idea: str
    coming_soon_suggestion: str | None
    # None for COMING_SOON runs, failed plans and runs made before Phase 2.
    brief: Brief | None
    # Why a FAILED run failed; None otherwise.
    failure_reason: str | None
    budget: int
    final_resolution: str
    forecast: Forecast | None
    tally: Tally | None
    # The anchor image every shot is rendered from; None until it exists.
    anchor_url: str | None
    # "generated" (priced in the forecast) or "uploaded" (the user's photo, free).
    anchor_source: Literal["generated", "uploaded"]
    # True only between the anchor being made and the first draft starting, once.
    anchor_can_regenerate: bool
    # Photos of the main shot, oldest first; they appear one by one while they are made.
    takes: list[TakeOut]
    take_price: int
    still_price: int
    # None while nothing is being made.
    progress: ProgressOut | None
    shots: list[ShotOut]
    pause: PauseOut | None
    video_url: str | None
    # Every version of the finished video, oldest first; empty until it is first changed.
    cuts: list[CutOut] = Field(default_factory=list)
    edit: EditOut | None = None
    demo_mode: bool


class RunSummaryOut(BaseModel):
    """One entry of GET /api/runs (the Idea screen's recent runs)."""

    id: str
    idea: str
    status: str
    budget: int
    spent: int
    created_at: datetime
