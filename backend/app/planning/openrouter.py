"""The real planner: prompts go through `validated_call`, so nothing unchecked comes back.

The LLM only plans. This class never touches credits; LLM dollars are read from the replies
and returned separately. Wired in by main.py when OPENROUTER_API_KEY is set.
"""

import logging
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from sqlmodel import Session

from app.catalog.catalog import Catalog, UnknownModel
from app.checks.frames import FrameError, sample_frames
from app.config import Settings
from app.llm.client import LlmClient, LlmMessage, LlmReply
from app.llm.validated import validated_call
from app.planning import prompts
from app.planning.schema import (
    Brief,
    BriefResult,
    EditableShot,
    EditPlan,
    Plan,
    PlanResult,
    RewriteResult,
    RouteResult,
    Shot,
)

logger = logging.getLogger(__name__)


def _frames(shot: EditableShot) -> list[bytes]:
    """Start, middle and end of the clip; none if it can't be read, and the words must do."""
    if shot.video is None:
        return []
    try:
        return sample_frames(shot.video, max_side=512)
    except FrameError:
        logger.warning("No frames for shot %s", shot.number, exc_info=True)
        return []


class _Meter:
    """Wraps a client and adds up what every attempt used, retries and fallbacks included.

    validated_call returns only the answer, so this is how a result reports what it cost.
    """

    def __init__(self, inner: LlmClient) -> None:
        self._inner = inner
        self.model_used = ""
        self.tokens_in = 0
        self.tokens_out = 0
        self.cost_usd = 0.0

    def complete(
        self, model: str, messages: list[LlmMessage], json_schema: dict[str, Any] | None
    ) -> LlmReply:
        reply = self._inner.complete(model, messages, json_schema)
        self.model_used = reply.model
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        self.cost_usd += reply.cost_usd
        return reply


class OpenRouterPlanner:
    def __init__(
        self,
        client: LlmClient,
        session_factory: Callable[[], Session],
        settings: Settings,
        catalog: Catalog | None = None,
    ) -> None:
        self._client = client
        self._session_factory = session_factory
        self._settings = settings
        self._catalog = catalog if catalog is not None else Catalog.load()

    def _call[T: BaseModel](
        self,
        purpose: str,
        primary: str,
        fallback: str,
        messages: list[LlmMessage],
        schema: type[T],
        extra_check: Callable[[T], None] | None = None,
        run_id: str | None = None,
    ) -> tuple[T, _Meter]:
        meter = _Meter(self._client)
        # Fresh session per call: validated_call commits after every attempt.
        with self._session_factory() as session:
            answer = validated_call(
                meter, session, run_id=run_id, purpose=purpose, primary=primary,
                fallback=fallback, messages=messages, schema=schema, extra_check=extra_check,
            )
        return answer, meter

    def route(self, idea: str, *, run_id: str | None = None) -> RouteResult:
        model = self._settings.small_job_model
        result, _ = self._call(
            "route", model, self._settings.fallback_model, prompts.route_messages(idea),
            RouteResult, run_id=run_id,
        )
        return result

    def brief(self, idea: str, *, run_id: str | None = None) -> BriefResult:
        brief, meter = self._call(
            "brief", self._settings.planner_model, self._settings.fallback_model,
            prompts.brief_messages(idea), Brief, run_id=run_id,
        )
        return BriefResult(
            brief=brief, model_used=meter.model_used, tokens_in=meter.tokens_in,
            tokens_out=meter.tokens_out, cost_usd=meter.cost_usd,
        )

    def plan(
        self, idea: str, brief: Brief, preset: str | None, *, run_id: str | None = None
    ) -> PlanResult:
        plan, meter = self._call(
            "plan", self._settings.planner_model, self._settings.fallback_model,
            prompts.plan_messages(idea, brief, preset, self._catalog), Plan,
            extra_check=lambda p: self._check_plan(p, brief), run_id=run_id,
        )
        return PlanResult(
            plan=plan, model_used=meter.model_used, tokens_in=meter.tokens_in,
            tokens_out=meter.tokens_out, cost_usd=meter.cost_usd,
        )

    def _check_plan(self, plan: Plan, brief: Brief) -> None:
        """Reject a plan the forecast could not price, so the model gets a retry."""
        plan.validate_against(brief)
        for shot in plan.shots:
            try:
                spec = self._catalog.get(shot.model)
            except UnknownModel:
                raise ValueError(
                    f"shot {shot.index} uses unknown model {shot.model}; pick one from the list"
                ) from None
            if not spec.image_to_video:
                raise ValueError(
                    f"shot {shot.index}: {shot.model} cannot do image-to-video; "
                    "pick a model from the list"
                )
            if not spec.allows_duration(shot.seconds):
                raise ValueError(
                    f"shot {shot.index}: {shot.model} does not allow {shot.seconds}s clips"
                )

    def rewrite_shot(
        self, brief: Brief, shot: Shot, feedback: str, *, run_id: str | None = None
    ) -> RewriteResult:
        result, _ = self._call(
            "rewrite", self._settings.planner_model, self._settings.fallback_model,
            prompts.rewrite_messages(brief, shot, feedback), RewriteResult, run_id=run_id,
        )
        return result

    def edit_video(
        self, brief: Brief, shots: list[EditableShot], request: str, *,
        on_screen: int | None = None, run_id: str | None = None
    ) -> EditPlan:
        """The model sees each clip's frames: from the words alone it can't tell which shot
        has the fault, or that the fault is already in the picture the clip starts from."""
        chosen = [shot.number for shot in shots]
        frames = {shot.number: _frames(shot) for shot in shots}
        result, _ = self._call(
            "edit", self._settings.edit_model, self._settings.vision_model,
            prompts.edit_messages(brief, shots, request, frames, on_screen), EditPlan,
            extra_check=lambda plan: plan.validate_against(chosen), run_id=run_id,
        )
        return result
