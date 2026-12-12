import pytest
from pydantic import ValidationError

from app.planning.schema import Plan, RouteResult, Shot


def make_shot(index: int, **overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "index": index,
        "description": "Hook: show it",
        "prompt": "A cat on a skateboard",
        "model": "ltx-2.5",
        "seconds": 4,
        "model_reason": "Cheap is enough",
    }
    data.update(overrides)
    return data


def test_plan_rejects_bad_indices() -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate({"title": "t", "shots": [make_shot(0), make_shot(2)]})
    with pytest.raises(ValidationError):
        Plan.model_validate({"title": "t", "shots": [make_shot(1), make_shot(0)]})


def test_plan_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        Shot.model_validate(make_shot(0, surprise="x"))
    with pytest.raises(ValidationError):
        Plan.model_validate({"title": "t", "shots": [make_shot(0)], "extra": 1})


def test_plan_rejects_zero_shots() -> None:
    with pytest.raises(ValidationError):
        Plan.model_validate({"title": "t", "shots": []})


def test_plan_accepts_valid_shots() -> None:
    plan = Plan.model_validate({"title": "t", "shots": [make_shot(0), make_shot(1)]})
    assert [s.index for s in plan.shots] == [0, 1]


def test_coming_soon_route_requires_suggestion() -> None:
    with pytest.raises(ValidationError):
        RouteResult(recipe=None, suggestion=None)
    assert RouteResult(recipe="shorts_ugc", suggestion=None).recipe == "shorts_ugc"
