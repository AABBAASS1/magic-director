"""Validation every plan must pass, LLM-made or fake, before any credit is spent.

`model` is only a string here: checking it against the catalog happens at
forecast time, so this module stays free of catalog imports.
"""

from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.assembly.look import Look


class _Strict(BaseModel):
    # extra="forbid" so an LLM inventing fields fails loudly instead of being ignored.
    model_config = ConfigDict(extra="forbid")


MustShowId = Literal["m1", "m2", "m3", "m4", "m5"]
AvoidId = Literal["a1", "a2", "a3", "a4", "a5"]


class MustShow(_Strict):
    id: MustShowId
    text: str = Field(min_length=1, max_length=80)


class AvoidItem(_Strict):
    id: AvoidId
    text: str = Field(min_length=1, max_length=80)


class Brief(_Strict):
    subject: str = Field(min_length=1, max_length=120)
    product: str | None = Field(default=None, max_length=120)
    setting: str = Field(min_length=1, max_length=120)
    style: str = Field(min_length=1, max_length=120)
    hook: str = Field(min_length=1, max_length=160)
    must_show: list[MustShow] = Field(min_length=1, max_length=5)
    avoid: list[AvoidItem] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        for items in (self.must_show, self.avoid):
            ids = [item.id for item in items]
            if len(ids) != len(set(ids)):
                raise ValueError("brief item ids must be unique")
        return self


class Shot(_Strict):
    index: int = Field(ge=0)
    description: str = Field(min_length=1, max_length=500)
    prompt: str = Field(min_length=1, max_length=1000)
    model: str
    seconds: int = Field(ge=1, le=60)
    model_reason: str
    # Brief must_show ids this shot covers; default [] so Phase 1 rows still load.
    covers: list[str] = Field(default_factory=list)


class Plan(_Strict):
    title: str = Field(min_length=1, max_length=120)
    shots: list[Shot] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def _indices_are_in_order(self) -> Self:
        if [shot.index for shot in self.shots] != list(range(len(self.shots))):
            raise ValueError("shot indices must be 0..n-1 in order")
        return self

    def validate_against(self, brief: Brief) -> None:
        """Raise ValueError (the shape validated_call's extra_check needs) if the plan
        and brief disagree: every must_show is covered, no shot covers an unknown id."""
        known = {item.id for item in brief.must_show}
        for shot in self.shots:
            for cover in shot.covers:
                if cover not in known:
                    raise ValueError(f"shot {shot.index} covers unknown item {cover}")
        covered = {cover for shot in self.shots for cover in shot.covers}
        for item in brief.must_show:
            if item.id not in covered:
                raise ValueError(f"must_show {item.id} is not covered by any shot")


class RouteResult(_Strict):
    """recipe=None means 'coming soon'; the user then gets a suggestion instead."""

    recipe: Literal["shorts_ugc"] | None
    suggestion: str | None = None

    @model_validator(mode="after")
    def _coming_soon_needs_suggestion(self) -> Self:
        if self.recipe is None and not self.suggestion:
            raise ValueError("suggestion is required when recipe is None")
        return self


class PlanResult(_Strict):
    plan: Plan
    model_used: str
    tokens_in: int
    tokens_out: int
    cost_usd: float


class BriefResult(_Strict):
    brief: Brief
    model_used: str
    tokens_in: int
    tokens_out: int
    cost_usd: float


class RewriteResult(_Strict):
    prompt: str = Field(min_length=1, max_length=1000)
    reason: str = Field(max_length=200)


class EditableShot(_Strict):
    """A shot of the finished video, as the planner sees it. Numbers start at 1, as on screen."""

    number: int
    description: str
    prompt: str
    look: Look
    # The clip as it is now, so a planner that can see looks at it.
    video: Path | None = None


class ShotEdit(_Strict):
    number: int = Field(ge=1)
    prompt: str = Field(min_length=1, max_length=1000)
    # What to change in the picture the clip starts from; None when only the action changes.
    picture: str | None = Field(max_length=300)


class EditPlan(_Strict):
    """What a typed change to the finished video asks for (spec F19). It holds no price:
    code works that out."""

    kind: Literal["look", "remake", "remove", "unsupported"]
    # What is drawn wrong in the shots, when that is what the user wants fixed.
    problem: str | None = Field(default=None, max_length=160)
    shots: list[int] = Field(max_length=12)
    # look: the change to add to what each shot has now.
    look: Look | None
    # remake: one entry per shot in `shots`.
    edits: list[ShotEdit] = Field(max_length=12)
    # unsupported: why, in one sentence for the user.
    reason: str = Field(max_length=200)

    @model_validator(mode="after")
    def _has_what_its_kind_needs(self) -> Self:
        if self.kind == "unsupported":
            if not self.reason.strip():
                raise ValueError("unsupported needs a reason")
            return self
        if not self.shots or len(set(self.shots)) != len(self.shots):
            raise ValueError("shots must list each changed shot once")
        if self.kind == "look" and (self.look is None or self.look.is_neutral):
            raise ValueError("a look change needs at least one number that is not 0")
        if self.kind == "remake" and sorted(e.number for e in self.edits) != sorted(self.shots):
            raise ValueError("a remake needs exactly one edit for every shot in shots")
        if self.kind == "remake" and self.problem and not all(e.picture for e in self.edits):
            # The clip would start from the same wrong picture and come out wrong again.
            raise ValueError("problem is set, so every edit needs a picture that corrects it")
        return self

    def validate_against(self, chosen: list[int]) -> None:
        """Raise ValueError if the plan touches a shot the user did not choose."""
        for number in self.shots:
            if number not in chosen:
                raise ValueError(f"shot {number} was not chosen; only {chosen} may change")
