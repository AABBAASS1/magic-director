"""The text sent to the image model for the anchor still."""

from app.planning.schema import Brief


def anchor_prompt(brief: Brief | None, idea: str) -> str:
    """One still frame of the brief's subject (and product). Runs made before briefs
    existed fall back to the idea."""
    if brief is None:
        return f"{idea}. A single still frame, vertical 9:16, no text."
    parts = [brief.subject]
    if brief.product:
        parts.append(f"with {brief.product}")
    text = " ".join(parts) + f", {brief.setting}. Style: {brief.style}."
    if brief.avoid:
        text += " Keep out: " + ", ".join(item.text for item in brief.avoid) + "."
    return text + " A single still frame, vertical 9:16, no text or logos."
