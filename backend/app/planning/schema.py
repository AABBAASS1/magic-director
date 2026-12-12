"""Validation every plan must pass, LLM-made or fake, before any credit is spent.

`model` is only a string here: checking it against the catalog happens at
forecast time, so this module stays free of catalog imports.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    # extra="forbid" so an LLM inventing fields fails loudly instead of being ignored.
    model_config = ConfigDict(extra="forbid")


class Shot(_Strict):
    index: int = Field(ge=0)
    description: str = Field(min_length=1, max_length=500)
    prompt: str = Field(min_length=1, max_length=1000)
    model: str
    seconds: int = Field(ge=1, le=60)
    model_reason: str


class Plan(_Strict):
    title: str = Field(min_length=1, max_length=120)
    shots: list[Shot] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def _indices_are_in_order(self) -> Self:
        if [shot.index for shot in self.shots] != list(range(len(self.shots))):
            raise ValueError("shot indices must be 0..n-1 in order")
        return self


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
