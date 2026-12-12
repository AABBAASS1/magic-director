"""The seam where a real LLM planner plugs in (Phase 2). The LLM only plans."""

from typing import Protocol

from app.planning.schema import PlanResult, RouteResult


class Planner(Protocol):
    def route(self, idea: str) -> RouteResult: ...

    def plan(self, idea: str, preset: str | None) -> PlanResult: ...
