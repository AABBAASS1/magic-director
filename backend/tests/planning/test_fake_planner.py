import pytest

from app.planning.fake import FakePlanner
from app.planning.schema import Plan


def test_routes_short_idea() -> None:
    assert FakePlanner().route("A dog surfing").recipe == "shorts_ugc"


@pytest.mark.parametrize("idea", ["A Documentary about bees", "10 MINUTES of calm", "my podcast"])
def test_routes_long_form_to_coming_soon_with_suggestion(idea: str) -> None:
    result = FakePlanner().route(idea)
    assert result.recipe is None
    assert result.suggestion is not None
    assert result.suggestion.startswith("A 30-second Short teaser: ")


@pytest.mark.parametrize(
    "idea", ["A Documentary about bees", "10 MINUTES of calm", "my podcast", "documentary"]
)
def test_suggestion_routes_to_a_short(idea: str) -> None:
    """Pressing "Make this Short instead" must not land on coming soon again."""
    planner = FakePlanner()
    suggestion = planner.route(idea).suggestion
    assert suggestion is not None
    assert planner.route(suggestion).recipe == "shorts_ugc"


def test_fake_plan_is_valid_and_deterministic() -> None:
    planner = FakePlanner()
    first = planner.plan("A dog surfing", None)
    second = planner.plan("A dog surfing", "any-preset")
    assert first == second
    assert [s.model for s in first.plan.shots] == ["ltx-2.5", "wan-3.0", "ltx-2.5"]
    assert sum(s.seconds for s in first.plan.shots) == 12
    assert first.model_used == "fake"
    assert (first.tokens_in, first.tokens_out, first.cost_usd) == (0, 0, 0.0)
    assert first.plan.title == "A dog surfing"


def test_max_length_idea_still_yields_valid_plan() -> None:
    idea = "x" * 4000
    result = FakePlanner().plan(idea, None)
    Plan.model_validate(result.plan.model_dump())
    assert len(result.plan.title) == 60
    assert all(len(s.prompt) <= 1000 and len(s.description) <= 500 for s in result.plan.shots)
