import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.catalog.catalog import Catalog, DurationRange
from app.forecast.forecast import drafts_caught, forecast
from app.planning.fake import FakePlanner
from app.planning.schema import PlanResult, Shot


def _plan(idea: str) -> PlanResult:
    planner = FakePlanner()
    return planner.plan(idea, planner.brief(idea).brief, None)

CATALOG = Catalog.load()


def _fake_shots() -> list[Shot]:
    return _plan("a product ad").plan.shots


def _shot(index: int, model: str, seconds: int) -> Shot:
    return Shot(
        index=index,
        description="d",
        prompt="p",
        model=model,
        seconds=seconds,
        model_reason="r",
    )


def test_forecast_fake_plan_1080p() -> None:
    result = forecast(_fake_shots(), CATALOG, "1080p", 0.5, "assumption", anchor=5)
    assert [s.policy for s in result.shots] == ["direct", "draft", "direct"]
    assert result.drafts == 192
    assert result.rerolls == 384
    assert result.finals == 1296
    assert result.total == 1877
    assert result.baseline == 1949
    assert result.anchor == 5
    assert result.saved == 72
    assert result.saved == result.baseline - result.total
    assert result.reroll_rate == 0.5
    assert result.reroll_source == "assumption"
    assert result.final_resolution == "1080p"
    assert [s.draft for s in result.shots] == [0, 192, 0]
    assert [s.final for s in result.shots] == [288, 720, 288]
    (line,) = result.savings
    assert line.source == "drafts_caught"
    assert line.basis == "estimate"
    assert line.credits == 72
    # Both round-ups are spelled out with their numbers, so the 72 can be redone by hand.
    assert line.formula == (
        "drafts caught (estimate) = re-rolls if no shot drafted − re-rolls as planned − drafts "
        "= ceil(0.50 × 1,296) − ceil(0.50 × 768) − 192 = 648 − 384 − 192 = 72"
    )


def test_forecast_fake_plan_720p() -> None:
    result = forecast(_fake_shots(), CATALOG, "720p", 0.5, "assumption")
    assert [s.policy for s in result.shots] == ["direct", "direct", "direct"]
    assert result.drafts == 0
    assert result.rerolls == 384
    assert result.finals == 768
    assert result.total == 1152
    assert result.baseline == 1152
    assert result.saved == 0


def test_drafts_caught_actual() -> None:
    def credits(attempts: list[int]) -> int:
        return drafts_caught([(120, 360, a) for a in attempts], [], None).credits

    assert credits([1, 1, 1, 1]) == -480
    assert credits([1, 2, 1, 1]) == -240
    assert credits([1, 3, 2, 1]) == 240


def test_actual_can_be_negative() -> None:
    line = drafts_caught([(192, 720, 1)], [288, 288], None)
    assert line.credits == -192
    assert line.basis == "actual"
    assert line.formula == (
        "drafts caught = sum of (re-rolls × (full − draft)) − sum of draft, "
        "over drafted shots = 0 − 192 = -192"
    )


def test_actual_regenerating_shot_once_is_336() -> None:
    line = drafts_caught([(192, 720, 2)], [288, 288], None)
    assert line.credits == 336


def test_wide_price_gap_saves() -> None:
    # wan-3.0 5 s: draft 480p = 240, full 1080p = 900.
    result = forecast([_shot(0, "wan-3.0", 5)], CATALOG, "1080p", 0.5, "assumption")
    assert result.shots[0].policy == "draft"
    assert (result.shots[0].draft, result.shots[0].final) == (240, 900)
    assert result.saved == 90


def test_forecast_rounds_rerolls_up() -> None:
    shot = [_shot(0, "ltx-2.5", 1)]
    half = forecast(shot, CATALOG, "1080p", 0.5, "assumption")
    assert half.shots[0].policy == "direct"
    assert half.drafts == 0
    assert half.rerolls == 36
    third = forecast(shot, CATALOG, "1080p", 0.3, "assumption")
    assert third.rerolls == 22  # ceil(21.6)


def test_rounding_has_no_float_noise() -> None:
    # 0.1 * 30 is 3.0000000000000004 in floats; the true answer is exactly 3.
    result = forecast([_shot(0, "ltx-2.5", 1)], CATALOG, "480p", 0.1, "assumption")
    assert result.finals == 24
    assert (
        forecast([_shot(0, "wan-3.0", 30)], CATALOG, "480p", 0.1, "assumption").rerolls
        == 144
    )
    assert drafts_caught([], [300], 0.1).credits == 0


def test_unsupported_final_resolution_raises() -> None:
    with pytest.raises(ValueError, match="does not support 480p"):
        forecast([_shot(0, "kling-2.6", 5)], CATALOG, "480p", 0.5, "assumption")


@st.composite
def _shot_lists(draw: st.DrawFn) -> tuple[list[Shot], str]:
    model_ids = [m.id for m in CATALOG.models]
    models = [
        CATALOG.get(draw(st.sampled_from(model_ids)))
        for _ in range(draw(st.integers(1, 12)))
    ]
    # One final resolution for the whole run, supported by every chosen model.
    common = set.intersection(*(set(m.rates) for m in models))
    if not common:
        models = [models[0]]
        common = set(models[0].rates)
    resolution = draw(st.sampled_from(sorted(common)))
    shots: list[Shot] = []
    for index, spec in enumerate(models):
        if isinstance(spec.durations, DurationRange):
            seconds = draw(st.integers(spec.durations.min, min(spec.durations.max, 60)))
        else:
            seconds = draw(st.sampled_from([s for s in spec.durations if s <= 60]))
        shots.append(_shot(index, spec.id, seconds))
    return shots, resolution


@settings(max_examples=500, deadline=None)
@given(
    data=_shot_lists(),
    rate=st.floats(min_value=0.01, max_value=1.0, allow_nan=False),
)
def test_estimated_savings_never_negative(
    data: tuple[list[Shot], str], rate: float
) -> None:
    shots, resolution = data
    result = forecast(shots, CATALOG, resolution, rate, "assumption")
    assert all(line.credits >= 0 for line in result.savings)
    assert result.saved == result.baseline - result.total


def test_finalize_cost_is_the_full_price_of_drafted_shots() -> None:
    """Render full quality re-renders drafted shots only; skipped shots reuse their render."""
    result = forecast(_fake_shots(), CATALOG, "1080p", 0.5, "assumption")
    assert result.finalize_cost == 720
    # Survives the JSON round trip the run table stores it through.
    assert type(result).model_validate_json(result.model_dump_json()).finalize_cost == 720


# ---- Task 17 fixes (critique F1, G1): every forecast figure carries its formula --------


def test_forecast_without_an_anchor_charge_keeps_the_old_totals() -> None:
    """An uploaded photo (or a run made before the anchor existed) pays 0 for the anchor."""
    result = forecast(_fake_shots(), CATALOG, "1080p", 0.5, "assumption")
    assert (result.anchor, result.total, result.baseline, result.saved) == (0, 1872, 1944, 72)
    assert result.anchor_formula == "anchor image = your own photo, no credits = 0"
    # A forecast saved before the field existed still loads, with no anchor charge.
    legacy = result.model_dump(exclude={"finalize_cost", "drafts_formula", "rerolls_formula",
        "finals_formula", "total_formula", "anchor_formula"})
    legacy.pop("anchor")
    assert type(result).model_validate(legacy).anchor == 0


def test_forecast_formulas_fake_plan_1080p() -> None:
    result = forecast(_fake_shots(), CATALOG, "1080p", 0.5, "assumption", anchor=5)
    assert result.anchor_formula == "anchor image = one still of the subject, made once = 5"
    assert result.drafts_formula == "drafts = sum of draft prices over drafted shots = 192"
    assert result.rerolls_formula == (
        "re-rolls = 0.50 × (sum of drafts over drafted shots + sum of full quality "
        "over skipped-draft shots), rounded up = 0.50 × (192 + 576) = 384"
    )
    assert result.finals_formula == (
        "full quality = sum of full-quality prices over all shots = 288 + 720 + 288 = 1,296"
    )
    assert result.total_formula == (
        "total = anchor image + drafts + re-rolls + full quality = 5 + 192 + 384 + 1,296 = 1,877"
    )


def test_rerolls_formula_shows_the_round_up() -> None:
    third = forecast([_shot(0, "ltx-2.5", 1)], CATALOG, "1080p", 0.3, "assumption")
    assert third.rerolls_formula == (
        "re-rolls = 0.30 × (sum of drafts over drafted shots + sum of full quality "
        "over skipped-draft shots), rounded up = 0.30 × (0 + 72) = 22"
    )


def test_formula_strings_use_only_glyphs_the_font_has() -> None:
    """The self-hosted Archivo subset has no Σ, ≈ or →; they would fall back to another font."""
    result = forecast(_fake_shots(), CATALOG, "1080p", 0.5, "assumption")
    texts = [
        result.drafts_formula, result.rerolls_formula, result.finals_formula,
        result.total_formula, *(line.formula for line in result.savings),
        *(shot.reason for shot in result.shots),
    ]
    for text in texts:
        assert not set(text) & {"Σ", "≈", "→"}, text
