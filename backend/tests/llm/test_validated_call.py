"""validated_call: retry once, fall back once, log every attempt, never touch credits."""

import dataclasses
import json

import pytest
from pydantic import BaseModel
from sqlmodel import Session, select

from app.llm.client import LlmAccountRefused, LlmUnavailable
from app.llm.scripted import ScriptedClient
from app.llm.validated import LlmFailed, validated_call
from app.runs.models import Job, LlmCall


class Answer(BaseModel):
    title: str
    count: int


GOOD = json.dumps({"title": "hi", "count": 2})
BAD = '{"title": "hi"'  # truncated JSON
MESSAGES = [{"role": "user", "content": "plan it"}]


def run(client: ScriptedClient, session: Session, **kwargs: object) -> Answer:
    return validated_call(
        client, session, run_id="r1", purpose="plan", primary="big", fallback="bigger",
        messages=MESSAGES, schema=Answer, **kwargs,  # type: ignore[arg-type]
    )


def rows(session: Session) -> list[LlmCall]:
    return list(session.exec(select(LlmCall).order_by(LlmCall.created_at)).all())  # type: ignore[arg-type]


def test_valid_first_answer(session: Session) -> None:
    client = ScriptedClient([GOOD])
    assert run(client, session) == Answer(title="hi", count=2)
    assert len(client.calls) == 1
    assert client.calls[0][2] == Answer.model_json_schema()
    [row] = rows(session)
    assert row.valid and not row.is_fallback and row.model == "big" and row.purpose == "plan"
    assert row.run_id == "r1" and row.error is None


def test_invalid_then_valid_retries_same_model(session: Session) -> None:
    client = ScriptedClient([BAD, GOOD])
    run(client, session)
    model, messages, _ = client.calls[1]
    assert model == "big"
    assert messages[-2] == {"role": "assistant", "content": BAD}
    assert messages[-1]["role"] == "user"
    assert "invalid" in messages[-1]["content"].lower()
    assert [r.valid for r in rows(session)] == [False, True]
    error = rows(session)[0].error
    assert error
    assert error[:30] in messages[-1]["content"]  # the real validation error is fed back


def test_two_invalid_then_fallback_valid(session: Session) -> None:
    client = ScriptedClient([BAD, '{"title": 1, "count": "x"}', GOOD])
    run(client, session)
    model, messages, _ = client.calls[2]
    assert model == "bigger"
    assert len(messages) == len(MESSAGES) + 2  # same corrective messages as the retry
    last = rows(session)[-1]
    assert last.is_fallback and last.valid and last.model == "bigger"


def test_three_invalid_answers_fail_with_zero_credits(session: Session) -> None:
    client = ScriptedClient([BAD, BAD, "not json at all"])
    with pytest.raises(LlmFailed) as caught:
        run(client, session)
    assert caught.value.purpose == "plan"
    assert caught.value.last_error
    assert len(rows(session)) == 3
    assert all(not r.valid for r in rows(session))
    assert session.exec(select(Job)).all() == []


def test_unavailable_counts_as_an_attempt(session: Session) -> None:
    client = ScriptedClient([LlmUnavailable("down"), GOOD])
    run(client, session)
    first, second = rows(session)
    assert not first.valid and first.error == "down" and first.model == "big"
    assert first.tokens_in == 0 and first.cost_usd == 0.0
    assert second.valid
    # nothing to correct after an outage: the retry sends the original messages
    assert client.calls[1][1] == MESSAGES


def test_extra_check_failure_is_retried(session: Session) -> None:
    def check(answer: Answer) -> None:
        if answer.count < 5:
            raise ValueError("count must be at least 5")

    client = ScriptedClient([GOOD, json.dumps({"title": "hi", "count": 9})])
    result = run(client, session, extra_check=check)
    assert result.count == 9
    assert "count must be at least 5" in client.calls[1][1][-1]["content"]
    assert [r.valid for r in rows(session)] == [False, True]


def test_long_errors_are_truncated(session: Session) -> None:
    def check(answer: Answer) -> None:
        raise ValueError("x" * 5000)

    client = ScriptedClient([GOOD, GOOD, GOOD])
    with pytest.raises(LlmFailed):
        run(client, session, extra_check=check)
    assert all(r.error is not None and len(r.error) <= 500 for r in rows(session))
    assert len(client.calls[1][1][-1]["content"]) < 2500


def test_all_attempts_unavailable_fail_with_three_rows(session: Session) -> None:
    client = ScriptedClient([LlmUnavailable("down")] * 3)
    with pytest.raises(LlmFailed):
        run(client, session)
    assert [r.model for r in rows(session)] == ["big", "big", "bigger"]
    assert session.exec(select(Job)).all() == []


class RoutedClient(ScriptedClient):
    """OpenRouter may serve a different model than requested; the log must show it."""

    def complete(self, model, messages, json_schema):  # type: ignore[no-untyped-def]
        reply = super().complete(model, messages, json_schema)
        return dataclasses.replace(reply, model="served-by-router")


def test_row_records_model_actually_used(session: Session) -> None:
    run(RoutedClient([GOOD]), session)
    [row] = rows(session)
    assert row.model == "served-by-router"


def test_a_refused_account_is_not_asked_again(session: Session) -> None:
    """A bad key or an empty balance fails the same way for every model."""
    client = ScriptedClient([LlmAccountRefused("HTTP 401")])
    with pytest.raises(LlmFailed) as caught:
        run(client, session)
    assert caught.value.last_error == "HTTP 401"
    assert len(rows(session)) == 1
