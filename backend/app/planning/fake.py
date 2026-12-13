"""Deterministic planner for tests and demo mode: no network, no randomness."""

import re

from app.planning.schema import Plan, PlanResult, RouteResult, Shot

_LONG_FORM_WORDS = ("documentary", "feature film", "episode", "minutes", "hour-long", "podcast")
# The word plus a leading article or count ("a documentary", "10 minutes"), so the
# suggestion still reads as a sentence once it is removed.
_LONG_FORM_PATTERN = re.compile(
    r"(?:\b(?:an?|the|\d+)\s+)?(?:" + "|".join(re.escape(w) for w in _LONG_FORM_WORDS) + r")",
    re.IGNORECASE,
)
# Lengths like "a 20-minute" or "2 hour" also read as long-form once the format word is gone.
_LENGTH_PATTERN = re.compile(r"(?:\b(?:an?|the)\s+)?\b\d+[\s-]*(?:minute|hour)s?\b", re.IGNORECASE)
_TITLE_CHARS = 60
# Ideas can be 4,000 chars but prompts max out at 1,000, so quote only a slice.
_IDEA_IN_PROMPT_CHARS = 300
# Shot descriptions are table labels. Only the middle beat quotes a short topic, so the
# three cards read as three different moments rather than the idea three times.
_TOPIC_CHARS = 40


def _short_topic(text: str) -> str:
    """The idea trimmed to _TOPIC_CHARS on a word boundary, with "…" if anything was cut."""
    if len(text) <= _TOPIC_CHARS:
        return text
    cut = text[: _TOPIC_CHARS - 1].rsplit(" ", 1)[0] or text[: _TOPIC_CHARS - 1]
    return cut.rstrip(" ,.;:") + "…"


class FakePlanner:
    def route(self, idea: str) -> RouteResult:
        lowered = idea.lower()
        if any(word in lowered for word in _LONG_FORM_WORDS):
            # Strip the long-form words so the suggestion itself routes to a Short.
            stripped = _LENGTH_PATTERN.sub(" ", _LONG_FORM_PATTERN.sub(" ", idea))
            topic = " ".join(stripped.split()) or "your idea"
            return RouteResult(recipe=None, suggestion=f"A 30-second Short teaser: {topic}")
        return RouteResult(recipe="shorts_ugc")

    def plan(self, idea: str, preset: str | None) -> PlanResult:
        """`preset` is accepted for the Planner interface but ignored in Phase 1."""
        text = idea.strip()
        quoted = text[:_IDEA_IN_PROMPT_CHARS]
        topic = _short_topic(text)
        shots = [
            Shot(
                index=0,
                description="Hook: a close-up that stops the scroll",
                prompt=f"Attention-grabbing opening shot for: {quoted}",
                model="ltx-2.5",
                seconds=4,
                model_reason="Cheap model is enough for a simple hook",
            ),
            Shot(
                index=1,
                description=f"Product moment: {topic}",
                prompt=f"The main subject in action, detailed and realistic, for: {quoted}",
                model="wan-3.0",
                seconds=4,
                model_reason="The key shot gets the stronger model",
            ),
            Shot(
                index=2,
                description="Payoff: the result, then a call to action",
                prompt=f"Closing shot with a clear call to action for: {quoted}",
                model="ltx-2.5",
                seconds=4,
                model_reason="Cheap model is enough for a simple closing shot",
            ),
        ]
        plan = Plan(title=text[:_TITLE_CHARS], shots=shots)
        return PlanResult(plan=plan, model_used="fake", tokens_in=0, tokens_out=0, cost_usd=0.0)
