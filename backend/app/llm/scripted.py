"""A scripted LlmClient for tests and demo wiring: replies (or errors) come back in order.

Every request is recorded in `.calls` as (model, messages, json_schema) so tests can assert
what was asked. Running out of replies is a loud AssertionError, never an IndexError.
"""

from typing import Any

from app.llm.client import LlmMessage, LlmReply

Call = tuple[str, list[LlmMessage], dict[str, Any] | None]


class ScriptedClient:
    def __init__(self, replies: list[str | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[Call] = []

    def complete(
        self, model: str, messages: list[LlmMessage], json_schema: dict[str, Any] | None
    ) -> LlmReply:
        self.calls.append((model, messages, json_schema))
        if len(self.calls) > len(self._replies):
            raise AssertionError(
                f"ScriptedClient ran out of replies: call {len(self.calls)}, "
                f"only {len(self._replies)} scripted"
            )
        reply = self._replies[len(self.calls) - 1]
        if isinstance(reply, Exception):
            raise reply
        return LlmReply(content=reply, model=model, tokens_in=0, tokens_out=0, cost_usd=0.0)
