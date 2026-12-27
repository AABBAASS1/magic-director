"""The LLM seam: one protocol, one reply type, one failure type.

Everything above this layer (planning, vision checks) depends on `LlmClient` only, so the
real OpenRouter client and the scripted test fake are interchangeable. The LLM only plans;
nothing here touches credits.
"""

from dataclasses import dataclass
from typing import Any, Protocol

# OpenAI chat format. Images go in as
# {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}}.
LlmMessage = dict[str, Any]


@dataclass(frozen=True)
class LlmReply:
    content: str
    model: str
    tokens_in: int
    tokens_out: int
    # US dollars. Never mixed with Magic Hour credits.
    cost_usd: float


class LlmUnavailable(Exception):
    """The LLM could not answer: network error, timeout, 5xx/429 after one retry, or a bad reply.

    Messages must never contain the API key or request headers.
    """


class LlmAccountRefused(LlmUnavailable):
    """The key or the balance was refused, so asking again or asking another model can't help."""


class LlmClient(Protocol):
    def complete(
        self, model: str, messages: list[LlmMessage], json_schema: dict[str, Any] | None
    ) -> LlmReply:
        """Ask `model`; with a schema, request strict JSON matching it."""
        ...
