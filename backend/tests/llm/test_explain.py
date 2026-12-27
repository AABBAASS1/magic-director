"""A failed LLM step is explained in words the owner can act on, naming the .env line."""

import httpx
import pytest

from app.llm.client import LlmUnavailable
from app.llm.explain import explain_llm_failure
from app.llm.openrouter import OpenRouterClient
from app.llm.validated import LlmFailed


def failed(text: str) -> LlmFailed:
    return LlmFailed("plan", text)


def test_bad_key() -> None:
    reason = explain_llm_failure(failed("OpenRouter rejected the request for x/y: HTTP 401 (No auth)"))
    assert "API key" in reason and "OPENROUTER_API_KEY" in reason


def test_bad_key_is_named_even_when_the_model_name_is_blank() -> None:
    """What the first real run hit: a blank PLANNER_MODEL and a refused key together."""
    reason = explain_llm_failure(
        failed("OpenRouter rejected the request for : HTTP 401 (User not found.)"))
    assert "OPENROUTER_API_KEY" in reason and "didn't fit" not in reason


def test_no_credits() -> None:
    reason = explain_llm_failure(failed("OpenRouter rejected the request for x/y: HTTP 402 (low)"))
    assert "credits" in reason and "openrouter.ai" in reason


@pytest.mark.parametrize("status", [400, 404])
def test_unknown_model_names_the_model_and_the_setting(status: int) -> None:
    reason = explain_llm_failure(failed(
        f"OpenRouter rejected the request for deepseek/nope: HTTP {status} (No endpoints found)"
    ))
    assert "deepseek/nope" in reason and "No endpoints found" in reason
    assert "PLANNER_MODEL" in reason


def test_unreachable() -> None:
    reason = explain_llm_failure(
        failed("OpenRouter unavailable after one retry: network error (ConnectError)")
    )
    assert "reach OpenRouter" in reason


def test_answers_that_did_not_fit() -> None:
    reason = explain_llm_failure(failed("1 validation error for Plan\nshots\n  Field required"))
    assert "didn't fit" in reason


def test_value_error_from_a_bad_plan_is_explained() -> None:
    assert "didn't fit" in explain_llm_failure(ValueError("must_show m2 is not covered"))


def test_rejection_carries_openrouters_own_message_and_never_the_key() -> None:
    key = "sk-or-v1-secret"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": f"No endpoints found for x/y ({key})"}})

    client = OpenRouterClient(key, httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(LlmUnavailable) as caught:
        client.complete("x/y", [{"role": "user", "content": "hi"}], None)
    text = str(caught.value)
    assert "x/y" in text and "HTTP 404" in text and "No endpoints found" in text
    assert key not in text
