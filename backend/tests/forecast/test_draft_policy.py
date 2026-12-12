from app.forecast.draft_policy import decide_draft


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
    assert low.policy == "direct"  # k = 4.33, 360 <= 519.6
    assert "4.33×" in low.reason


def test_zero_reroll_rate_skips() -> None:
    decision = decide_draft(1, 1000, 0.0)
    assert decision.policy == "direct"
    assert (
        decision.reason == "Skip draft: no re-rolls expected, so a draft can't pay off"
    )
