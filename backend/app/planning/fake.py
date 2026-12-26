"""Deterministic planner for tests and demo mode: no network, no randomness."""

import re

from app.assembly.look import Look
from app.planning.schema import (
    AvoidItem,
    Brief,
    BriefResult,
    EditableShot,
    EditPlan,
    MustShow,
    Plan,
    PlanResult,
    RewriteResult,
    RouteResult,
    Shot,
    ShotEdit,
)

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
_PROMPT_MAX = 1000
_REASON_MAX = 200
# "<item> missing: <note>" or "<item> seen: <note>", as written by checks.brief_check.flag_reason.
_FLAG_PATTERN = re.compile(r"^(.+?) (missing|seen): ")

# Words the demo planner reads as a look change, with what each does at full strength.
_LOOK_WORDS: tuple[tuple[str, dict[str, int]], ...] = (
    (r"black and white|greyscale|grayscale|monochrome", {"saturation": -100}),
    (r"(?:less|reduce|lower) (?:the )?contrast", {"contrast": -30}),
    (r"(?<!less )(?<!reduce )(?<!lower )contrast", {"contrast": 30}),
    (r"(?:less|fewer) colou?rs?|muted|faded|desaturat\w*", {"saturation": -30}),
    (r"more colou?rs?|vivid|vibrant|saturated", {"saturation": 30}),
    (r"dark\w*|dim\w*|moody|moodier", {"brightness": -30}),
    (r"bright\w*|light(?:er|en)", {"brightness": 30}),
    (r"warm\w*|golden", {"warmth": 30}),
    (r"cool\w*|colder|bluer|blueish", {"warmth": -30}),
    (r"vignette|dark(?:er)? (?:corners|edges)", {"vignette": 40}),
)
_SHOT_PATTERN = re.compile(r"\b(?:shot|scene|part) (\d+)")
_REMOVE_PATTERN = re.compile(r"(delete|remove|cut)\b")
_SOUND_PATTERN = re.compile(r"\b(?:music|sound|audio|voice ?over|song|captions?|subtitles?)\b")


def _look_from_words(request: str) -> Look:
    lowered = request.lower()
    strength = 1.0
    if re.search(r"\b(?:a bit|a little|slightly|a touch)\b", lowered):
        strength = 0.5
    elif re.search(r"\b(?:much|a lot|very|way)\b", lowered):
        strength = 1.8
    total = Look()
    for pattern, change in _LOOK_WORDS:
        if re.search(rf"\b(?:{pattern})\b", lowered):
            scaled = {name: max(-100, min(100, round(value * strength)))
                      if abs(value) < 100 else value for name, value in change.items()}
            total = total.plus(Look(**scaled))
    return total


def _short_topic(text: str) -> str:
    """The idea trimmed to _TOPIC_CHARS on a word boundary, with "…" if anything was cut."""
    if len(text) <= _TOPIC_CHARS:
        return text
    cut = text[: _TOPIC_CHARS - 1].rsplit(" ", 1)[0] or text[: _TOPIC_CHARS - 1]
    return cut.rstrip(" ,.;:") + "…"


class FakePlanner:
    """`key_model` renders the middle shot; `simple_model` the other two."""

    # Class defaults, so a test double with its own __init__ still plans.
    _key_model = "wan-3.0"
    _simple_model = "ltx-2.5"

    def __init__(self, key_model: str = "wan-3.0", simple_model: str | None = None) -> None:
        self._key_model = key_model
        # The demo pairs a strong key shot with cheap ones; any other key model does all three.
        self._simple_model = simple_model or ("ltx-2.5" if key_model == "wan-3.0" else key_model)

    def route(self, idea: str, *, run_id: str | None = None) -> RouteResult:
        lowered = idea.lower()
        if any(word in lowered for word in _LONG_FORM_WORDS):
            # Strip the long-form words so the suggestion itself routes to a Short.
            stripped = _LENGTH_PATTERN.sub(" ", _LONG_FORM_PATTERN.sub(" ", idea))
            topic = " ".join(stripped.split()) or "your idea"
            return RouteResult(recipe=None, suggestion=f"A 30-second Short teaser: {topic}")
        return RouteResult(recipe="shorts_ugc")

    def brief(self, idea: str, *, run_id: str | None = None) -> BriefResult:
        topic = _short_topic(idea.strip())
        brief = Brief(
            subject=topic,
            product=None,
            setting="a bright, lived-in room",
            style="handheld UGC, natural light",
            hook=f"Stop the scroll: {topic}",
            must_show=[
                MustShow(id="m1", text="the product, clearly visible"),
                MustShow(id="m2", text="the product in use"),
            ],
            avoid=[AvoidItem(id="a1", text="on-screen text and logos")],
        )
        return BriefResult(brief=brief, model_used="fake", tokens_in=0, tokens_out=0, cost_usd=0.0)

    def plan(
        self, idea: str, brief: Brief, preset: str | None, *, run_id: str | None = None
    ) -> PlanResult:
        """`preset` is accepted for the Planner interface but ignored in Phase 1."""
        text = idea.strip()
        quoted = text[:_IDEA_IN_PROMPT_CHARS]
        topic = _short_topic(text)
        ids = [item.id for item in brief.must_show]
        # Whatever the brief says, every must_show is covered: the first on the opening and
        # closing shots, the rest on the middle one.
        middle = ids[1:] or ids[:1]
        look = f"{brief.subject}, {brief.setting}, {brief.style}"
        shots = [
            Shot(
                index=0,
                description="Hook: a close-up that stops the scroll",
                prompt=f"Attention-grabbing opening shot, {look}, for: {quoted}",
                model=self._simple_model,
                seconds=4,
                model_reason="Cheap model is enough for a simple hook",
                covers=ids[:1],
            ),
            Shot(
                index=1,
                description=f"Product moment: {topic}",
                prompt=f"The main subject in action, detailed and realistic, {look}, for: {quoted}",
                model=self._key_model,
                seconds=4,
                model_reason="The key shot gets the stronger model",
                covers=middle,
            ),
            Shot(
                index=2,
                description="Payoff: the result, then a call to action",
                prompt=f"Closing shot with a clear call to action, {look}, for: {quoted}",
                model=self._simple_model,
                seconds=4,
                model_reason="Cheap model is enough for a simple closing shot",
                covers=ids[:1],
            ),
        ]
        plan = Plan(title=text[:_TITLE_CHARS], shots=shots)
        return PlanResult(plan=plan, model_used="fake", tokens_in=0, tokens_out=0, cost_usd=0.0)

    def rewrite_shot(
        self, brief: Brief, shot: Shot, feedback: str, *, run_id: str | None = None
    ) -> RewriteResult:
        """A natural rewrite. Feedback derived from a check flag ("<item> missing: <note>")
        puts that item in frame; anything else is the user's own words, added as a clause."""
        missing: list[str] = []
        unwanted: list[str] = []
        for part in feedback.split("; "):
            found = _FLAG_PATTERN.match(part.strip())
            if found:
                (missing if found.group(2) == "missing" else unwanted).append(found.group(1))
        if missing or unwanted:
            clauses = [f"{item} clearly in frame, centred and well lit" for item in missing]
            clauses += [f"no {item} anywhere in the shot" for item in unwanted]
            addition = ", ".join(clauses)
            if unwanted and not missing:
                reason = "Keeps out what the check saw and shouldn't be there."
            elif "product in use" in " ".join(missing).lower():
                reason = "Adds the product in use, which the check didn't see."
            else:
                reason = f"Puts {', '.join(missing)} in frame, which the check didn't see."
        else:
            note = feedback.strip().rstrip(".!")
            addition = f"and {note[:1].lower()}{note[1:]}" if note else ""
            reason = f"Applies your note: {note[:1].lower()}{note[1:]}."
        base = shot.prompt.rstrip(" .")
        room = _PROMPT_MAX - len(addition) - 2
        prompt = f"{base[: max(room, 0)].rstrip(' ,')}, {addition}" if addition else base
        return RewriteResult(prompt=prompt[:_PROMPT_MAX], reason=reason[:_REASON_MAX])

    def edit_video(
        self, brief: Brief, shots: list[EditableShot], request: str, *,
        on_screen: int | None = None, run_id: str | None = None
    ) -> EditPlan:
        """Known look words are a look change, sound is a no, and anything else is a remake
        with the user's words added to each prompt."""
        named = [int(n) for n in _SHOT_PATTERN.findall(request.lower())]
        shots = [shot for shot in shots if shot.number in named] or shots
        numbers = [shot.number for shot in shots]
        if named and _REMOVE_PATTERN.match(request.strip().lower()):
            return EditPlan(kind="remove", shots=numbers, look=None, edits=[], reason="")
        if _SOUND_PATTERN.search(request.lower()):
            return EditPlan(kind="unsupported", shots=[], look=None, edits=[],
                            reason="Sound and captions can't be changed here.")
        look = _look_from_words(request)
        if not look.is_neutral:
            return EditPlan(kind="look", shots=numbers, look=look, edits=[], reason="")
        note = request.strip().rstrip(".!")[:500]
        edits = []
        for shot in shots:
            base = shot.prompt.rstrip(" .")[: _PROMPT_MAX - len(note) - 2]
            edits.append(ShotEdit(number=shot.number, prompt=f"{base}, {note}", picture=None))
        return EditPlan(kind="remake", shots=numbers, look=None, edits=edits, reason="")
