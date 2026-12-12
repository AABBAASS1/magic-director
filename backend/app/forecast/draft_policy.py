"""The one place that decides whether a shot is drafted first or rendered directly."""

from fractions import Fraction
from math import ceil
from typing import Literal

from pydantic import BaseModel


class DraftDecision(BaseModel):
    policy: Literal["draft", "direct"]
    reason: str


def decide_draft(draft_cost: int, full_cost: int, reroll_rate: float) -> DraftDecision:
    """Draft only when a draft is expected to pay for itself.

    A draft costs d. Each expected re-roll then costs d instead of the full price f, so
    drafting saves r x (f - d) and costs d. It wins when r x (f - d) > d, which is the
    same as f > k x d with k = (1 + r) / r. k is rounded UP to 2 places (exact Fractions):
    rounding down could let a slightly unprofitable shot draft, while rounding up keeps
    f > k x d  =>  r x (f - d) > d. The number shown is the number compared.
    """
    if reroll_rate <= 0:
        return DraftDecision(
            policy="direct",
            reason="Skip draft: no re-rolls expected, so a draft can't pay off",
        )
    rate = Fraction(str(reroll_rate))  # the decimal the user typed, no binary float noise
    k_exact = (1 + rate) / rate
    k_ratio = Fraction(ceil(k_exact * 100), 100)
    k = float(k_ratio)  # only for display; the comparison uses the exact Fraction
    # "exactly k times" is a tie and a tie skips the draft.
    if full_cost > k_ratio * draft_cost:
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
