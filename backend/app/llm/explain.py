"""Turn a failed LLM step into one sentence the owner can act on.

The raw error stays in the log and in the LlmCall rows; this is what the screen shows.
"""

import re

from app.llm.validated import LlmFailed

_REJECTED = re.compile(
    r"rejected the request for (?P<model>\S*): HTTP (?P<status>\d{3})(?: \((?P<msg>.*)\))?", re.S
)


def explain_llm_failure(error: Exception) -> str:
    text = error.last_error if isinstance(error, LlmFailed) else str(error)
    rejected = _REJECTED.search(text)
    if rejected:
        status, model = int(rejected["status"]), rejected["model"]
        said = f" OpenRouter said: {rejected['msg'].strip()}." if rejected["msg"] else ""
        if status in (401, 403):
            return ("OpenRouter didn't accept the API key. Check OPENROUTER_API_KEY in .env "
                    "(one line, no quotes or spaces), then restart npm run dev.")
        if status == 402:
            return ("Your OpenRouter account is out of credits. Add some at openrouter.ai, "
                    "then try again.")
        return (f"OpenRouter refused the model {model} (HTTP {status}).{said} Check PLANNER_MODEL, "
                "SMALL_JOB_MODEL and FALLBACK_MODEL in .env, then restart npm run dev.")
    if "unavailable" in text or "unreadable" in text:
        return ("Couldn't reach OpenRouter, or it sent a broken reply. Check your internet "
                "connection and try again.")
    return ("The planner's answers didn't fit the plan three times. Try again, or set a "
            "stronger PLANNER_MODEL in .env.")
