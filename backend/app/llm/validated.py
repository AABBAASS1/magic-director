"""validated_call: every LLM answer is checked before anything trusts it.

Order: primary, primary again with the bad answer and the error fed back, then the fallback
model with the same corrective messages. A refused key or balance stops it at once. One
`LlmCall` row is committed per attempt, so the log survives even when `LlmFailed` is raised.
Nothing here touches credits.
"""

import time
from collections.abc import Callable

from pydantic import BaseModel, ValidationError
from sqlmodel import Session

from app.llm.client import (
    LlmAccountRefused,
    LlmClient,
    LlmMessage,
    LlmReply,
    LlmUnavailable,
)
from app.runs.models import LlmCall

ERROR_FOR_MODEL_MAX = 2000
ERROR_FOR_LOG_MAX = 500


class LlmFailed(Exception):
    """Every attempt failed. Carries the purpose and the last error text."""

    def __init__(self, purpose: str, last_error: str) -> None:
        super().__init__(f"LLM call '{purpose}' failed after retry and fallback: {last_error}")
        self.purpose = purpose
        self.last_error = last_error


def validated_call[T: BaseModel](
    client: LlmClient,
    session: Session,
    *,
    run_id: str | None,
    purpose: str,
    primary: str,
    fallback: str,
    messages: list[LlmMessage],
    schema: type[T],
    extra_check: Callable[[T], None] | None = None,
) -> T:
    json_schema = schema.model_json_schema()
    sent = list(messages)
    last_error = "no attempt made"
    for model, is_fallback in ((primary, False), (primary, False), (fallback, True)):
        started = time.monotonic()
        try:
            reply = client.complete(model, sent, json_schema)
        except LlmUnavailable as exc:
            last_error = str(exc)
            _log(session, run_id, purpose, model, None, False, is_fallback, last_error)
            if isinstance(exc, LlmAccountRefused):
                break
            continue
        try:
            result = schema.model_validate_json(reply.content)
            if extra_check is not None:
                extra_check(result)
        except (ValidationError, ValueError) as exc:  # ValidationError is a ValueError
            last_error = str(exc)
            _log(session, run_id, purpose, model, reply, False, is_fallback, last_error)
            sent = [
                *messages,
                {"role": "assistant", "content": reply.content},
                {
                    "role": "user",
                    "content": "Your answer was invalid. Fix this and answer again with valid "
                    f"JSON only:\n{last_error[:ERROR_FOR_MODEL_MAX]}",
                },
            ]
            continue
        _log(session, run_id, purpose, model, reply, True, is_fallback, None,
             seconds=time.monotonic() - started)
        return result
    raise LlmFailed(purpose, last_error)


def _log(
    session: Session,
    run_id: str | None,
    purpose: str,
    requested_model: str,
    reply: LlmReply | None,
    valid: bool,
    is_fallback: bool,
    error: str | None,
    seconds: float | None = None,
) -> None:
    session.add(
        LlmCall(
            run_id=run_id,
            purpose=purpose,
            model=reply.model if reply else requested_model,
            tokens_in=reply.tokens_in if reply else 0,
            tokens_out=reply.tokens_out if reply else 0,
            cost_usd=reply.cost_usd if reply else 0.0,
            valid=valid,
            is_fallback=is_fallback,
            error=error[:ERROR_FOR_LOG_MAX] if error else None,
            seconds=seconds,
        )
    )
    session.commit()
