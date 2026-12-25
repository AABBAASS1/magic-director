"""On-brief check: do a draft's frames show what the brief asked for? (spec F7)

A vision model (or the deterministic fake) answers per item: seen / missing / unclear.
The check only reports. It never blocks, never spends credits and never re-renders: any
failure becomes "Not checked" and the shot stays approvable. Vision cost is US dollars in
`LlmCall` rows, never part of the credits tally.
"""

import base64
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from app.checks.frames import FrameError, sample_frames
from app.config import Settings
from app.llm.client import LlmClient, LlmMessage
from app.llm.validated import LlmFailed, validated_call
from app.planning.prompts import brief_text, fenced
from app.planning.schema import Brief
from app.runs.models import Run, ShotRow
from app.runs.service import CheckResult, DraftCheck

logger = logging.getLogger(__name__)

NOT_CHECKED = "Not checked"
ON_BRIEF = "On brief"
# The one demo flag: shot 1's first draft. Shot 1 is the only fake-plan shot that covers m2.
FAKE_MISSING_ID = "m2"
FAKE_MISSING_NOTE = "Product not shown in use"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemVerdict(_Strict):
    id: str
    state: Literal["seen", "missing", "unclear"]
    note: str = Field(max_length=120)


class BriefVerdict(_Strict):
    # One entry per covered must_show id.
    items: list[ItemVerdict]
    # Only the avoid items the model actually saw.
    avoid_seen: list[ItemVerdict]
    # What could not exist as shown ("the can has a plastic screw cap and a pull tab");
    # None when the shot looks real, and in checks stored before this was asked.
    broken: str | None = Field(default=None, max_length=120)


class StoredCheck(_Strict):
    """What ShotRow.check_json holds: the outcome plus the evidence behind it."""

    flagged: bool
    label: str
    score: float | None
    verdict: BriefVerdict | None


class BriefChecker(Protocol):
    def check(
        self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
    ) -> BriefVerdict:
        """`attempt` is the shot's draft attempt number, 1-based; the real checker ignores it."""
        ...


class FakeBriefChecker:
    """Deterministic: m2 is missing on its shot's first draft, everything else is seen."""

    def check(
        self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
    ) -> BriefVerdict:
        items = []
        for item_id in covers:
            if item_id == FAKE_MISSING_ID and attempt == 1:
                items.append(ItemVerdict(id=item_id, state="missing", note=FAKE_MISSING_NOTE))
            else:
                items.append(ItemVerdict(id=item_id, state="seen", note="Visible in the frames"))
        return BriefVerdict(items=items, avoid_seen=[])


def vision_messages(brief: Brief, covers: list[str], frames: list[bytes]) -> list[LlmMessage]:
    # Ids are fixed literals (m1.., a1..) so they may sit outside the fence; the user's words
    # (the item text) appear only inside it.
    wanted = [item.id for item in brief.must_show if item.id in covers]
    avoid = [item.id for item in brief.avoid]
    text = (
        "These are 3 frames (start, middle, end) of one draft clip of a short vertical video. "
        "For each item in `items`, say whether it is seen, missing or unclear in the frames, "
        "with a one-line note. Answer with exactly one entry per covered id. In `avoid_seen`, "
        "list only the avoid items you actually see (empty if none).\n"
        "Then look at the product and the hands on their own, whatever the brief says. In "
        "`broken`, name the worst thing that could not exist in real life: a part that does not "
        "belong on that object (a can's lid that peels off like a jar's, a second opening), an "
        "object that melts, splits or merges with a hand, or extra fingers. Say what is wrong in "
        "a few words. Use null if the shot looks real; blurry or misspelled lettering is not "
        "broken.\n\n"
        f"Covered must_show ids: {', '.join(wanted)}\n"
        f"Avoid ids: {', '.join(avoid) or '(none)'}\n"
        "Each id's text is in the brief below.\n\n"
        f"{fenced('brief', brief_text(brief))}"
    )
    content: list[dict[str, object]] = [{"type": "text", "text": text}]
    for frame in frames:
        encoded = base64.b64encode(frame).decode("ascii")
        content.append(
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}}
        )
    return [
        {"role": "system", "content": "You check video frames against a brief. "
         "Answer with JSON only, matching the schema you are given. No prose."},
        {"role": "user", "content": content},
    ]


def check_verdict_ids(verdict: BriefVerdict, brief: Brief, covers: list[str]) -> None:
    """Raise ValueError (validated_call's extra_check shape) unless every covered id has
    exactly one verdict and no id is unknown."""
    got = [item.id for item in verdict.items]
    if sorted(got) != sorted(set(covers)):
        raise ValueError(
            f"items must have exactly one verdict for each of {sorted(set(covers))}; got {got}"
        )
    avoid_ids = {item.id for item in brief.avoid}
    seen = [item.id for item in verdict.avoid_seen]
    if len(seen) != len(set(seen)) or not set(seen) <= avoid_ids:
        raise ValueError(f"avoid_seen may only list each of {sorted(avoid_ids)} once; got {seen}")


class OpenRouterBriefChecker:
    def __init__(
        self,
        client: LlmClient,
        session_factory: Callable[[], Session],
        settings: Settings,
        run_id: str,
    ) -> None:
        self._client = client
        self._session_factory = session_factory
        self._settings = settings
        self._run_id = run_id

    def check(
        self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
    ) -> BriefVerdict:
        with self._session_factory() as session:
            return validated_call(
                self._client, session, run_id=self._run_id, purpose="vision",
                primary=self._settings.vision_model,
                fallback=self._settings.vision_fallback_model,
                messages=vision_messages(brief, covers, frames), schema=BriefVerdict,
                extra_check=lambda verdict: check_verdict_ids(verdict, brief, covers),
            )


class OnBriefCheck:
    """A DraftCheck for one run: built with that run's brief and a BriefChecker."""

    def __init__(self, brief: Brief | None, checker: BriefChecker) -> None:
        # brief is None for a run made before Phase 2: nothing to check against.
        self._brief = brief
        self._checker = checker

    def check(self, shot: ShotRow, video: Path) -> CheckResult:
        try:
            return self._check(shot, video)
        except (LlmFailed, FrameError):
            logger.warning("On-brief check failed for shot %s", shot.id, exc_info=True)
        except Exception:
            logger.exception("On-brief check crashed for shot %s", shot.id)
        return not_checked()

    def _check(self, shot: ShotRow, video: Path) -> CheckResult:
        if self._brief is None:
            return not_checked()
        covers: list[str] = json.loads(shot.covers_json)
        known = {item.id for item in self._brief.must_show}
        covers = [c for c in covers if c in known]
        frames = sample_frames(video)
        verdict = self._checker.check(self._brief, covers, frames, shot.draft_attempts)
        return result_for(self._brief, covers, verdict)


def not_checked() -> CheckResult:
    stored = StoredCheck(flagged=False, label=NOT_CHECKED, score=None, verdict=None)
    return CheckResult(
        flagged=False, label=NOT_CHECKED, score=None, details_json=stored.model_dump_json()
    )


def result_for(brief: Brief, covers: list[str], verdict: BriefVerdict) -> CheckResult:
    text: dict[str, str] = {item.id: item.text for item in brief.must_show}
    text.update({item.id: item.text for item in brief.avoid})
    missing = [item for item in verdict.items if item.state == "missing"]
    flagged = bool(missing or verdict.avoid_seen or verdict.broken)
    if missing:
        label = f"{text.get(missing[0].id, missing[0].id)} missing"
    elif verdict.avoid_seen:
        label = f"{text.get(verdict.avoid_seen[0].id, verdict.avoid_seen[0].id)} seen"
    elif verdict.broken:
        label = verdict.broken
    else:
        label = ON_BRIEF
    seen = sum(1 for item in verdict.items if item.state == "seen")
    score = seen / len(covers) if covers else None
    stored = StoredCheck(flagged=flagged, label=label, score=score, verdict=verdict)
    return CheckResult(
        flagged=flagged, label=label, score=score, details_json=stored.model_dump_json(),
        reason=flag_reason(text, verdict) if flagged else None,
    )


def flag_reason(text: dict[str, str], verdict: BriefVerdict) -> str:
    """Why a shot was flagged, as feedback for the rewrite: "the product in use missing:
    Product not shown in use". The notes are model output, so only ever sent to the planner
    inside its fenced feedback block."""
    parts = [f"{text.get(i.id, i.id)} missing: {i.note}" for i in verdict.items
             if i.state == "missing"]
    parts += [f"{text.get(i.id, i.id)} seen: {i.note}" for i in verdict.avoid_seen]
    if verdict.broken:
        parts.append(f"this looks wrong and must look like the real object: {verdict.broken}")
    return "; ".join(parts)


def check_factory(
    checker_for_run: Callable[[str], BriefChecker],
) -> Callable[[Run], list[DraftCheck]]:
    """The per-run checks RunService asks for: the brief and checker are the run's own, so
    the DraftCheck protocol (shot, video) stays as it was."""

    def build(run: Run) -> list[DraftCheck]:
        brief = Brief.model_validate_json(run.brief_json) if run.brief_json else None
        return [OnBriefCheck(brief, checker_for_run(run.id))]

    return build
