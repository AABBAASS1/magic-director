"""The seam where a real LLM planner plugs in. The LLM only plans."""

from typing import Protocol

from app.planning.schema import (
    Brief,
    BriefResult,
    EditableShot,
    EditPlan,
    PlanResult,
    RewriteResult,
    RouteResult,
    Shot,
)


class Planner(Protocol):
    def route(self, idea: str, *, run_id: str | None = None) -> RouteResult: ...

    def brief(self, idea: str, *, run_id: str | None = None) -> BriefResult: ...

    def plan(
        self, idea: str, brief: Brief, preset: str | None, *, run_id: str | None = None
    ) -> PlanResult: ...

    def rewrite_shot(
        self, brief: Brief, shot: Shot, feedback: str, *, run_id: str | None = None
    ) -> RewriteResult: ...

    def edit_video(
        self, brief: Brief, shots: list[EditableShot], request: str, *,
        on_screen: int | None = None, run_id: str | None = None
    ) -> EditPlan:
        """`on_screen` is the shot the player is on, for words like "this"."""
        ...
