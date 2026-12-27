"""`python -m app` starts the API server."""

import os
from collections.abc import Mapping

import uvicorn

from app.config import Settings
from app.main import create_app

# Settings people change in .env that a shell variable of the same name silently beats.
_SHELL_OVERRIDES = ("HOST", "BACKEND_PORT", "DEMO_MODE", "MAGIC_HOUR_API_KEY",
                    "OPENROUTER_API_KEY", "DATABASE_URL")


def startup_lines(settings: Settings, environ: Mapping[str, str]) -> list[str]:
    """Plain lines saying where the API listens, what is real, and what overrides .env."""
    planner = (
        f"Planner: real (OpenRouter, {settings.planner_model})"
        if settings.llm_enabled
        else "Planner: demo (no OPENROUTER_API_KEY)"
    )
    videos = (
        "Videos: demo, nothing is charged."
        if settings.demo_mode
        else f"Videos: REAL Magic Hour credits, at most {settings.default_budget:,} per run."
    )
    lines = [
        f"Imagine Engine API on http://{settings.host}:{settings.backend_port}",
        f"{planner}. {videos}",
    ]
    for name in _SHELL_OVERRIDES:
        if name in environ:
            lines.append(
                f"Note: {name} is set in your shell, and the shell wins over .env. "
                f"Run `unset {name}` and start again to use the .env value."
            )
    return lines


def main() -> None:
    settings = Settings()
    for line in startup_lines(settings, os.environ):
        print(line, flush=True)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.backend_port)


if __name__ == "__main__":
    main()
