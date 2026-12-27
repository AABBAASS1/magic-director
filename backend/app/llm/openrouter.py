"""OpenRouter chat completions over httpx.

Retry rule: exactly one retry on network error, timeout, 429 or 5xx. Any other 4xx fails at
once (a second try cannot help). Failure text is built from status codes and exception
class names only, so the API key and Authorization header can never leak into it.
"""

from typing import Any

import httpx

from app.llm.client import LlmAccountRefused, LlmMessage, LlmReply, LlmUnavailable

URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT_SECONDS = 60.0


class OpenRouterClient:
    def __init__(self, api_key: str, http: httpx.Client) -> None:
        self._api_key = api_key
        self._http = http

    def complete(
        self, model: str, messages: list[LlmMessage], json_schema: dict[str, Any] | None
    ) -> LlmReply:
        payload: dict[str, Any] = {"model": model, "messages": messages, "usage": {"include": True}}
        if json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": json_schema},
            }
            # Providers of one model differ a lot in speed, and some ignore the schema.
            payload["provider"] = {"sort": "throughput", "require_parameters": True}
            if model.startswith("deepseek/"):
                # Thinking first would only make a short, schema-checked answer slower.
                payload["reasoning"] = {"enabled": False}
        response = self._post_with_one_retry(payload)
        return self._parse(model, response)

    def _post_with_one_retry(self, payload: dict[str, Any]) -> httpx.Response:
        failure = ""
        for _attempt in range(2):
            try:
                response = self._http.post(
                    URL,
                    json=payload,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    timeout=TIMEOUT_SECONDS,
                )
            except httpx.HTTPError as error:
                failure = f"network error ({type(error).__name__})"
                continue
            status = response.status_code
            if status == 429 or status >= 500:
                failure = f"HTTP {status}"
                continue
            if status == 404 and "provider" in payload:
                # No provider offers all of that for this model: any provider will do.
                payload = {k: v for k, v in payload.items() if k not in ("provider", "reasoning")}
                failure = f"HTTP {status}"
                continue
            if status >= 400:
                refusal = LlmAccountRefused if status in (401, 402) else LlmUnavailable
                raise refusal(
                    f"OpenRouter rejected the request for {payload['model']}: HTTP {status}"
                    + self._said(response)
                )
            return response
        raise LlmUnavailable(f"OpenRouter unavailable after one retry: {failure}")

    def _said(self, response: httpx.Response) -> str:
        """OpenRouter's own error message, short, with the key removed if it echoed it."""
        try:
            message = str(response.json()["error"]["message"])
        except (ValueError, KeyError, TypeError):
            return ""
        if self._api_key:
            message = message.replace(self._api_key, "[key]")
        return f" ({message[:200]})"

    @staticmethod
    def _parse(requested_model: str, response: httpx.Response) -> LlmReply:
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LlmUnavailable("OpenRouter sent an unreadable reply") from error
        if not isinstance(content, str):
            raise LlmUnavailable("OpenRouter sent an unreadable reply")
        usage = body.get("usage") or {}
        try:
            return LlmReply(
                content=content,
                model=body.get("model") or requested_model,
                tokens_in=int(usage.get("prompt_tokens") or 0),
                tokens_out=int(usage.get("completion_tokens") or 0),
                cost_usd=float(usage.get("cost") or 0.0),
            )
        except (AttributeError, TypeError, ValueError) as error:
            raise LlmUnavailable("OpenRouter sent unreadable usage numbers") from error
