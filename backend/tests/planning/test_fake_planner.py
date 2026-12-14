import pytest

from app.planning.fake import FakePlanner
from app.planning.schema import Plan, PlanResult


def _plan(idea: str) -> PlanResult:
    planner = FakePlanner()
    return planner.plan(idea, planner.brief(idea).brief, None)


def test_routes_short_idea() -> None:
    assert FakePlanner().route("A dog surfing").recipe == "shorts_ugc"


@pytest.mark.parametrize("idea", ["A Documentary about bees", "10 MINUTES of calm", "my podcast"])
def test_routes_long_form_to_coming_soon_with_suggestion(idea: str) -> None:
    result = FakePlanner().route(idea)
    assert result.recipe is None
    assert result.suggestion is not None
    assert result.suggestion.startswith("A 30-second Short teaser: ")


@pytest.mark.parametrize(
    "idea",
    [
        "A Documentary about bees",
        "10 MINUTES of calm",
        "my podcast",
        "documentary",
        "a 20-minute documentary",
    ],
)
def test_suggestion_routes_to_a_short(idea: str) -> None:
    """Pressing "Make this Short instead" must not land on coming soon again."""
    planner = FakePlanner()
    suggestion = planner.route(idea).suggestion
    assert suggestion is not None
    assert planner.route(suggestion).recipe == "shorts_ugc"


def test_fake_plan_is_valid_and_deterministic() -> None:
    planner = FakePlanner()
    first = planner.plan("A dog surfing", planner.brief("A dog surfing").brief, None)
    second = planner.plan("A dog surfing", planner.brief("A dog surfing").brief, "any-preset")
    assert first == second
    assert [s.model for s in first.plan.shots] == ["ltx-2.5", "wan-3.0", "ltx-2.5"]
    assert sum(s.seconds for s in first.plan.shots) == 12
    assert first.model_used == "fake"
    assert (first.tokens_in, first.tokens_out, first.cost_usd) == (0, 0, 0.0)
    assert first.plan.title == "A dog surfing"


def test_max_length_idea_still_yields_valid_plan() -> None:
    idea = "x" * 4000
    result = _plan(idea)
    Plan.model_validate(result.plan.model_dump())
    assert len(result.plan.title) == 60
    assert all(len(s.prompt) <= 1000 and len(s.description) <= 500 for s in result.plan.shots)


def test_shot_descriptions_are_short_and_distinct() -> None:
    """The plan table reads as three different shots, not the idea three times."""
    idea = "A 30-second ad for a reusable bottle that keeps drinks cold for a whole day"
    shots = _plan(idea).plan.shots
    descriptions = [shot.description for shot in shots]

    assert len(set(descriptions)) == 3
    assert descriptions[0].startswith("Hook")
    assert descriptions[1].startswith("Product moment")
    assert descriptions[2].startswith("Payoff")
    # Label + ": " + a topic trimmed to at most 40 characters.
    assert all(len(d) <= len("Product moment: ") + 40 for d in descriptions)
    assert idea not in " ".join(descriptions)
    # The prompts still carry the full idea for the video model.
    assert all(idea in shot.prompt for shot in shots)


def test_short_topic_is_kept_whole() -> None:
    shots = _plan("A dog surfing").plan.shots
    assert [s.description for s in shots] == [
        "Hook: a close-up that stops the scroll",
        "Product moment: A dog surfing",
        "Payoff: the result, then a call to action",
    ]


def test_three_beats_read_differently() -> None:
    """Critique F20: hook, product moment and payoff are three different beats, not one
    topic repeated, so a reviewer can tell the cards apart at a glance."""
    shots = _plan("A dog surfing").plan.shots
    beats = [shot.description.split(":", 1)[1] for shot in shots]
    assert len(set(beats)) == 3
    assert sum("A dog surfing" in beat for beat in beats) <= 1


def test_suggestion_drops_hyphenated_lengths() -> None:
    suggestion = FakePlanner().route("a 20-minute documentary about bees").suggestion
    assert suggestion == "A 30-second Short teaser: about bees"


def test_fake_brief_is_deterministic_and_valid() -> None:
    first = FakePlanner().brief("A dog surfing")
    assert first == FakePlanner().brief("A dog surfing")
    assert [(m.id, m.text) for m in first.brief.must_show] == [
        ("m1", "the product, clearly visible"),
        ("m2", "the product in use"),
    ]
    assert (first.model_used, first.tokens_in, first.tokens_out, first.cost_usd) == (
        "fake", 0, 0, 0.0)


def test_fake_covers_and_validation() -> None:
    planner = FakePlanner()
    brief = planner.brief("A dog surfing").brief
    result = planner.plan("A dog surfing", brief, None)
    assert [s.covers for s in result.plan.shots] == [["m1"], ["m2"], ["m1"]]
    result.plan.validate_against(brief)


def test_fake_prompts_carry_brief_words() -> None:
    planner = FakePlanner()
    brief = planner.brief("A dog surfing").brief
    for shot in planner.plan("A dog surfing", brief, None).plan.shots:
        assert brief.subject in shot.prompt
        assert brief.setting in shot.prompt
        assert brief.style in shot.prompt


def test_max_length_idea_still_yields_valid_brief_and_plan() -> None:
    planner = FakePlanner()
    brief = planner.brief("x" * 4000).brief
    result = planner.plan("x" * 4000, brief, None)
    assert all(len(s.prompt) <= 1000 for s in result.plan.shots)


def _shot_and_brief():  # type: ignore[no-untyped-def]
    planner = FakePlanner()
    brief = planner.brief("A dog surfing").brief
    return planner, brief, planner.plan("A dog surfing", brief, None).plan.shots[1]


def test_fake_rewrite_adds_user_feedback_as_a_natural_clause() -> None:
    planner, brief, shot = _shot_and_brief()
    result = planner.rewrite_shot(brief, shot, "More sunlight.")
    assert result.prompt == f"{shot.prompt.rstrip(' .')}, and more sunlight"
    assert result.reason == "Applies your note: more sunlight."
    assert "fake" not in result.prompt.lower() + result.reason.lower()


def test_fake_rewrite_for_a_check_flag_puts_the_item_in_frame() -> None:
    planner, brief, shot = _shot_and_brief()
    flag = "the product in use missing: Product not shown in use"
    result = planner.rewrite_shot(brief, shot, flag)
    assert "the product in use clearly in frame" in result.prompt
    assert "Product not shown in use" not in result.prompt
    assert "missing:" not in result.prompt
    assert result.reason == "Adds the product in use, which the check didn't see."
    assert planner.rewrite_shot(brief, shot, flag) == result  # deterministic


def test_fake_rewrite_is_trimmed_to_the_prompt_limit() -> None:
    planner, brief, shot = _shot_and_brief()
    for feedback in ("y" * 2000, "logo missing: " + "z" * 600):
        result = planner.rewrite_shot(brief, shot, feedback)
        assert len(result.prompt) <= 1000
        assert len(result.reason) <= 200
