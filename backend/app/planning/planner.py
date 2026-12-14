"""The seam where a real LLM planner plugs in . The LLM only plans."""

from typing import Protocol

from app.planning.schema import Brief, BriefResult, PlanResult, RewriteResult, RouteResult, Shot


class Planner(Protocol):
    def route(self, idea: str) -> RouteResult: ...

    def brief(self, idea: str) -> BriefResult: ...

    def plan(self, idea: str, brief: Brief, preset: str | None) -> PlanResult: ...

    def rewrite_shot(self, brief: Brief, shot: Shot, feedback: str) -> RewriteResult: ...
