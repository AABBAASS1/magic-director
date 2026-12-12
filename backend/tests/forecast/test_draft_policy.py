from fractions import Fraction

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.forecast.draft_policy import decide_draft
from app.forecast.forecast import drafts_caught


def test_ratio_exactly_k_skips_draft() -> None:
    decision = decide_draft(96, 288, 0.5)
    assert decision.policy == "direct"
    assert decision.reason == (
        "Skip draft: full quality (288) costs at most 3× the draft (96), so a draft can't pay off"
    )


def test_wide_ratio_drafts() -> None:
    decision = decide_draft(192, 720, 0.5)
    assert decision.policy == "draft"
    assert (
        decision.reason
        == "Draft first: full quality (720) costs more than 3× the draft (192)"
    )


def test_higher_reroll_rate_lowers_threshold() -> None:
    high = decide_draft(120, 360, 1.0)
    assert high.policy == "draft"  # k = 2, 360 > 240
    low = decide_draft(120, 360, 0.3)
    assert low.policy == "direct"  # k = 4.34, 360 <= 520.8
    assert "4.34×" in low.reason


def test_zero_reroll_rate_skips() -> None:
    decision = decide_draft(1, 1000, 0.0)
    assert decision.policy == "direct"
    assert (
        decision.reason == "Skip draft: no re-rolls expected, so a draft can't pay off"
    )


@pytest.mark.parametrize(
    ("draft", "full", "rate"),
    [(127, 550, 0.3), (555, 5600, 0.11), (109, 230, 0.9)],
)
def test_rounding_never_makes_drafting_unprofitable(
    draft: int, full: int, rate: float
) -> None:
    # k rounded down used to let these draft although r x (f - d) < d.
    assert decide_draft(draft, full, rate).policy == "direct"


def _smallest_drafting_full(draft: int, rate: float) -> int:
    """Smallest f that decide_draft drafts, found by searching around the exact k."""
    r = Fraction(str(rate))
    guess = int((1 + r) / r * draft)
    f = max(draft, guess - 3)
    while decide_draft(draft, f, rate).policy != "draft":
        f += 1
    return f


@given(
    rate=st.sampled_from([0.3, 0.11, 0.9, 0.7, 0.13, 0.5, 0.25]),
    draft=st.integers(min_value=1, max_value=40000),
)
def test_smallest_drafting_shot_never_has_negative_estimate(
    rate: float, draft: int
) -> None:
    full = _smallest_drafting_full(draft, rate)
    assert drafts_caught([(draft, full, 1)], [], rate).credits >= 0
