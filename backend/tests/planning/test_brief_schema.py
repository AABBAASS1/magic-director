import pytest
from pydantic import ValidationError

from app.planning.schema import AvoidItem, Brief, MustShow, Plan, Shot


def _brief(**overrides: object) -> Brief:
    data: dict[str, object] = {
        "subject": "a reusable bottle",
        "product": None,
        "setting": "a sunny kitchen",
        "style": "handheld UGC",
        "hook": "Still cold after a whole day",
        "must_show": [MustShow(id="m1", text="the bottle"), MustShow(id="m2", text="a sip")],
        "avoid": [AvoidItem(id="a1", text="logos")],
    }
    data.update(overrides)
    return Brief.model_validate(data)


def _shot(index: int, covers: list[str]) -> Shot:
    return Shot(
        index=index,
        description="d",
        prompt="p",
        model="ltx-2.5",
        seconds=4,
        model_reason="r",
        covers=covers,
    )


def test_brief_needs_one_must_show() -> None:
    with pytest.raises(ValidationError):
        _brief(must_show=[])


def test_brief_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError):
        _brief(must_show=[MustShow(id="m1", text="a"), MustShow(id="m1", text="b")])
    with pytest.raises(ValidationError):
        _brief(avoid=[AvoidItem(id="a1", text="a"), AvoidItem(id="a1", text="b")])


def test_brief_limits() -> None:
    with pytest.raises(ValidationError):
        MustShow.model_validate({"id": "m6", "text": "x"})
    with pytest.raises(ValidationError):
        MustShow.model_validate({"id": "m1", "text": "x" * 81})
    with pytest.raises(ValidationError, match="at most 5 items"):
        _brief(avoid=[AvoidItem(id=f"a{i}", text="x") for i in (1, 2, 3, 4, 5)] * 2)
    with pytest.raises(ValidationError, match="at most 5 items"):
        _brief(must_show=[MustShow(id=f"m{i}", text="x") for i in (1, 2, 3, 4, 5)] * 2)
    with pytest.raises(ValidationError, match="Extra inputs"):
        Brief.model_validate({**_brief().model_dump(), "budget": 9000})
    assert _brief(avoid=[]).avoid == []


def test_shot_covers_defaults_to_empty() -> None:
    shot = Shot.model_validate(
        {"index": 0, "description": "d", "prompt": "p", "model": "m", "seconds": 4,
         "model_reason": "r"}
    )
    assert shot.covers == []


def test_uncovered_must_show_fails_validation() -> None:
    plan = Plan(title="t", shots=[_shot(0, ["m1"])])
    with pytest.raises(ValueError, match="must_show m2 is not covered by any shot"):
        plan.validate_against(_brief())


def test_unknown_cover_id_fails_validation() -> None:
    plan = Plan(title="t", shots=[_shot(0, ["m1", "m2"]), _shot(1, ["m9"])])
    with pytest.raises(ValueError, match="shot 1 covers unknown item m9"):
        plan.validate_against(_brief())


def test_covered_plan_validates() -> None:
    Plan(title="t", shots=[_shot(0, ["m1"]), _shot(1, ["m2"])]).validate_against(_brief())
