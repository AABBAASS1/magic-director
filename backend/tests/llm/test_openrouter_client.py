"""OpenRouter client: request shape, usage parsing, retry rules and secret hygiene.

Every test uses httpx.MockTransport; nothing here touches the network.
"""

import json
from collections.abc import Callable

import httpx
import pytest

from app.config import Settings
from app.llm.client import LlmAccountRefused, LlmUnavailable
from app.llm.openrouter import OpenRouterClient
from app.llm.scripted import ScriptedClient

SECRET = "k-secret"
OK_BODY = {
    "choices": [{"message": {"content": "{}"}}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0001},
    "model": "x",
}
MESSAGES = [{"role": "user", "content": "hi"}]
SCHEMA = {"type": "object", "properties": {}}


def make_client(handler: Callable[[httpx.Request], httpx.Response]) -> OpenRouterClient:
    return OpenRouterClient(SECRET, httpx.Client(transport=httpx.MockTransport(handler)))


def counting(responses: list[httpx.Response | Exception]) -> tuple[OpenRouterClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = responses[len(seen) - 1]
        if isinstance(item, Exception):
            raise item
        return item

    return make_client(handler), seen


def test_sends_schema_and_reads_usage() -> None:
    client, seen = counting([httpx.Response(200, json=OK_BODY)])
    reply = client.complete("m", MESSAGES, SCHEMA)
    assert (reply.content, reply.model, reply.tokens_in, reply.tokens_out, reply.cost_usd) == (
        "{}",
        "x",
        10,
        5,
        0.0001,
    )
    request = seen[0]
    assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {SECRET}"
    body = json.loads(request.content)
    assert body["model"] == "m"
    assert body["messages"] == MESSAGES
    assert body["usage"] == {"include": True}
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "answer", "strict": True, "schema": SCHEMA},
    }


def test_no_schema_means_no_response_format() -> None:
    client, seen = counting([httpx.Response(200, json=OK_BODY)])
    client.complete("m", MESSAGES, None)
    assert "response_format" not in json.loads(seen[0].content)


def test_missing_usage_and_model_fall_back() -> None:
    body = {"choices": [{"message": {"content": "hi"}}]}
    client, _ = counting([httpx.Response(200, json=body)])
    reply = client.complete("asked", MESSAGES, None)
    assert (reply.model, reply.tokens_in, reply.tokens_out, reply.cost_usd) == ("asked", 0, 0, 0.0)


def test_server_error_retries_once_then_unavailable() -> None:
    client, seen = counting([httpx.Response(503), httpx.Response(503)])
    with pytest.raises(LlmUnavailable):
        client.complete("m", MESSAGES, None)
    assert len(seen) == 2


def test_retry_succeeds_on_second_attempt() -> None:
    client, seen = counting([httpx.Response(429), httpx.Response(200, json=OK_BODY)])
    assert client.complete("m", MESSAGES, None).content == "{}"
    assert len(seen) == 2


def test_network_error_and_timeout_retry_once() -> None:
    client, seen = counting([httpx.ConnectError("down"), httpx.ReadTimeout("slow")])
    with pytest.raises(LlmUnavailable):
        client.complete("m", MESSAGES, None)
    assert len(seen) == 2


def test_client_error_is_not_retried() -> None:
    client, seen = counting([httpx.Response(401, text="bad key")])
    with pytest.raises(LlmUnavailable):
        client.complete("m", MESSAGES, None)
    assert len(seen) == 1


@pytest.mark.parametrize(("status", "account_wide"), [(401, True), (402, True), (404, False)])
def test_only_key_and_balance_refusals_are_account_wide(status: int, account_wide: bool) -> None:
    client, _ = counting([httpx.Response(status)])
    with pytest.raises(LlmUnavailable) as caught:
        client.complete("m", MESSAGES, None)
    assert isinstance(caught.value, LlmAccountRefused) is account_wide


def test_malformed_success_body_is_unavailable() -> None:
    client, _ = counting([httpx.Response(200, json={"choices": []})])
    with pytest.raises(LlmUnavailable):
        client.complete("m", MESSAGES, None)


@pytest.mark.parametrize(
    "responses",
    [
        [httpx.Response(503), httpx.Response(503)],
        [httpx.Response(401, text=f"echo Bearer {SECRET}")],
        [httpx.ConnectError(f"cannot reach with {SECRET}"), httpx.ConnectError("down")],
        [httpx.Response(200, json={"choices": []})],
    ],
)
def test_api_key_never_in_exception_text(responses: list[httpx.Response | Exception]) -> None:
    client, _ = counting(responses)
    with pytest.raises(LlmUnavailable) as caught:
        client.complete("m", MESSAGES, None)
    text = f"{caught.value!s} {caught.value!r}"
    assert SECRET not in text
    assert "Authorization" not in text


def test_scripted_client_returns_and_raises_in_order_and_records_calls() -> None:
    scripted = ScriptedClient(["one", LlmUnavailable("down")])
    assert scripted.complete("m1", MESSAGES, SCHEMA).content == "one"
    with pytest.raises(LlmUnavailable):
        scripted.complete("m2", MESSAGES, None)
    assert scripted.calls == [("m1", MESSAGES, SCHEMA), ("m2", MESSAGES, None)]


def test_scripted_client_out_of_replies_is_a_clear_assertion() -> None:
    with pytest.raises(AssertionError, match="ScriptedClient"):
        ScriptedClient([]).complete("m", MESSAGES, None)


def test_llm_enabled_follows_a_non_blank_key() -> None:
    assert not Settings(openrouter_api_key="").llm_enabled
    assert not Settings(openrouter_api_key="   ").llm_enabled
    assert Settings(openrouter_api_key="k").llm_enabled


def test_the_api_key_never_shows_in_a_repr_or_dump() -> None:
    settings = Settings(openrouter_api_key="sk-very-secret-key")
    assert "sk-very-secret-key" not in repr(settings)
    assert "sk-very-secret-key" not in str(settings)
    assert "sk-very-secret-key" not in str(settings.model_dump())
    assert settings.openrouter_api_key.get_secret_value() == "sk-very-secret-key"


@pytest.mark.parametrize(
    "usage",
    [
        "free",
        [1, 2],
        {"prompt_tokens": "lots"},
        {"completion_tokens": {"n": 1}},
        {"cost": "cheap"},
    ],
)
def test_malformed_usage_is_unavailable(usage: object) -> None:
    body = {**OK_BODY, "usage": usage}
    client = make_client(lambda request: httpx.Response(200, json=body))
    with pytest.raises(LlmUnavailable) as caught:
        client.complete("m", MESSAGES, None)
    assert SECRET not in str(caught.value)


def test_asks_for_the_fastest_provider_that_keeps_to_the_schema() -> None:
    client, seen = counting([httpx.Response(200, json=OK_BODY)] * 3)
    client.complete("deepseek/x", MESSAGES, SCHEMA)
    client.complete("other/x", MESSAGES, SCHEMA)
    client.complete("deepseek/x", MESSAGES, None)
    fast, other, free_text = (json.loads(request.content) for request in seen)
    assert fast["provider"] == {"sort": "throughput", "require_parameters": True}
    assert fast["reasoning"] == {"enabled": False}
    assert "reasoning" not in other  # some models refuse to have it turned off
    assert "provider" not in free_text


def test_takes_any_provider_when_none_offers_all_of_that() -> None:
    client, seen = counting([httpx.Response(404, json={"error": {"message": "No endpoints"}}),
                             httpx.Response(200, json=OK_BODY)])
    assert client.complete("deepseek/x", MESSAGES, SCHEMA).content == "{}"
    again = json.loads(seen[1].content)
    assert "provider" not in again and "reasoning" not in again
    assert again["response_format"]["type"] == "json_schema"
