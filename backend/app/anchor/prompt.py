"""The text sent to the image model for the anchor still."""

from app.planning.schema import Brief

# How each take differs from the others, in order; the last is for "Make another".
FRAMINGS = (
    "medium shot, the subject whole in the frame",
    "close-up, the subject filling the frame",
    "wide shot, the setting around the subject",
    "low angle, looking up at the subject",
)


def anchor_prompt(brief: Brief | None, idea: str, take: int | None = None) -> str:
    """One still frame of the brief's subject (and product). Runs made before briefs
    existed fall back to the idea. `take` picks a framing when there are several."""
    base = _base_prompt(brief, idea)
    return base if take is None else f"{base} Framing: {FRAMINGS[take % len(FRAMINGS)]}."


def still_prompt(shot_prompt: str) -> str:
    """One shot's picture, drawn from the chosen look."""
    return (
        "Keep the same product and style as the image. Show this shot a moment "
        "before its action happens (a can that will be opened is still closed): "
        f"{shot_prompt}"
    )


def _base_prompt(brief: Brief | None, idea: str) -> str:
    if brief is None:
        return f"{idea}. A single still frame, vertical 9:16, no text."
    parts = [brief.subject]
    if brief.product:
        parts.append(f"with {brief.product}")
    text = " ".join(parts) + f", {brief.setting}. Style: {brief.style}."
    if brief.avoid:
        text += " Keep out: " + ", ".join(item.text for item in brief.avoid) + "."
    return text + " A single still frame, vertical 9:16, no text or logos."
