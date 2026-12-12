"""Deterministic planner for tests and demo mode: no network, no randomness."""

from app.planning.schema import Plan, PlanResult, RouteResult, Shot

_LONG_FORM_WORDS = ("documentary", "feature film", "episode", "minutes", "hour-long", "podcast")
_TITLE_CHARS = 60
# Ideas can be 4,000 chars but prompts max out at 1,000, so quote only a slice.
_IDEA_IN_PROMPT_CHARS = 300


class FakePlanner:
    def route(self, idea: str) -> RouteResult:
        lowered = idea.lower()
        if any(word in lowered for word in _LONG_FORM_WORDS):
            return RouteResult(recipe=None, suggestion=f"A 30-second Short teaser: {idea}")
        return RouteResult(recipe="shorts_ugc")

    def plan(self, idea: str, preset: str | None) -> PlanResult:
        """`preset` is accepted for the Planner interface but ignored in Phase 1."""
        text = idea.strip()
        quoted = text[:_IDEA_IN_PROMPT_CHARS]
        shots = [
            Shot(
                index=0,
                description=f"Hook: {quoted}",
                prompt=f"Attention-grabbing opening shot for: {quoted}",
                model="ltx-2.5",
                seconds=4,
                model_reason="Cheap model is enough for a simple hook",
            ),
            Shot(
                index=1,
                description=f"Product in action: {quoted}",
                prompt=f"The main subject in action, detailed and realistic, for: {quoted}",
                model="wan-3.0",
                seconds=4,
                model_reason="The key shot gets the stronger model",
            ),
            Shot(
                index=2,
                description=f"Call to action: {quoted}",
                prompt=f"Closing shot with a clear call to action for: {quoted}",
                model="ltx-2.5",
                seconds=4,
                model_reason="Cheap model is enough for a simple closing shot",
            ),
        ]
        plan = Plan(title=text[:_TITLE_CHARS], shots=shots)
        return PlanResult(plan=plan, model_used="fake", tokens_in=0, tokens_out=0, cost_usd=0.0)
