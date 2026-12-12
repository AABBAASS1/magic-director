"""The one place that decides whether a shot is drafted first or rendered directly."""

from fractions import Fraction
from typing import Literal

from pydantic import BaseModel


class DraftDecision(BaseModel):
    policy: Literal["draft", "direct"]
    reason: str


def decide_draft(draft_cost: int, full_cost: int, reroll_rate: float) -> DraftDecision:
    """Draft only when a draft is expected to pay for itself.

    A draft costs d. Each expected re-roll then costs d instead of the full price f, so
    drafting saves r x (f - d) and costs d. It wins when r x (f - d) > d, which is the
    same as f > k x d with k = (1 + r) / r. k is rounded to 2 places so the number shown
    to the user is the number used in the comparison.
    """
    if reroll_rate <= 0:
        return DraftDecision(
            policy="direct",
            reason="Skip draft: no re-rolls expected, so a draft can't pay off",
        )
    k = round((1 + reroll_rate) / reroll_rate, 2)
    # Fraction(str(k)) is the decimal the user sees, with no binary float noise, so
    # "exactly k times" is a tie and a tie skips the draft.
    if full_cost > Fraction(str(k)) * draft_cost:
        return DraftDecision(
            policy="draft",
            reason=(
                f"Draft first: full quality ({full_cost:,}) costs more than "
                f"{k:g}× the draft ({draft_cost:,})"
            ),
        )
    return DraftDecision(
        policy="direct",
        reason=(
            f"Skip draft: full quality ({full_cost:,}) costs at most "
            f"{k:g}× the draft ({draft_cost:,}), so a draft can't pay off"
        ),
    )
