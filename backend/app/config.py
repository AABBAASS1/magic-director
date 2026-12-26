"""Application settings, read from environment variables and the repo-root .env."""

from pathlib import Path
from typing import Any, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> parents[2] is the repo root. Resolving from this file
# (not the working directory) means the same .env is found however we start the app.
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"
_DEMO_DB = f"sqlite:///{DEFAULT_DATA_DIR / 'imagine.db'}"
_REAL_DB = f"sqlite:///{DEFAULT_DATA_DIR / 'imagine-real.db'}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    host: str = "0.0.0.0"
    backend_port: int = 8000
    frontend_port: int = 5173
    demo_mode: bool = True

    database_url: str = _DEMO_DB
    media_dir: Path = DEFAULT_DATA_DIR / "media"

    # Seconds between provider polls while a render runs; tests set 0.
    poll_interval: float = 0.5

    default_budget: int = 2500
    reroll_rate: float = 0.5
    reroll_min_runs: int = 10
    default_final_resolution: str = "1080p"

    # Used only when demo_mode is off. Every render then costs real credits.
    magic_hour_api_key: SecretStr = SecretStr("")
    # Models the planner may use for real video, comma-separated catalog ids.
    video_models: str = "ltx-2.5"

    # OpenRouter. A blank key means demo mode: the fake LLM answers.
    openrouter_api_key: SecretStr = SecretStr("")
    # OpenRouter retires models: `npm run precheck` says when one of these is gone.
    planner_model: str = "deepseek/deepseek-v4.1-flash-1214"
    small_job_model: str = "deepseek/deepseek-v4.1-flash-1214"
    fallback_model: str = "anthropic/claude-sonnet-4.5"
    vision_model: str = "google/gemini-3.5-flash-lite"
    # Reads a typed change to the finished video while looking at its frames, and checks a
    # redrawn picture. Rare calls that decide what gets bought, so a stronger model.
    edit_model: str = "anthropic/claude-sonnet-5.6"
    vision_fallback_model: str = "openai/gpt-4o-mini"
    anchor_max_upload_mb: int = 10

    # Photos of the main shot to choose from before anything else is made.
    look_takes: int = Field(default=3, ge=1, le=3)
    # One picture of every shot, to look at before any video is bought.
    shot_previews: bool = True

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openrouter_api_key.get_secret_value().strip())

    @model_validator(mode="after")
    def _real_runs_get_their_own_database(self) -> Self:
        """A run approved in demo mode, where nothing costs anything, must never carry on
        with real credits after a restart. So real mode starts from a database of its own."""
        if not self.demo_mode and self.database_url == _DEMO_DB:
            self.database_url = _REAL_DB
        return self

    @property
    def magic_hour_key(self) -> str:
        return self.magic_hour_api_key.get_secret_value().strip()

    @property
    def video_model_ids(self) -> list[str]:
        return [name.strip() for name in self.video_models.split(",") if name.strip()]

    @field_validator("*", mode="before")
    @classmethod
    def blank_means_default(cls, value: Any, info: Any) -> Any:
        """A blank line in .env (`PLANNER_MODEL=`) means the default, as .env.example says."""
        if isinstance(value, str) and value.strip() == "":
            return cls.model_fields[info.field_name].default
        return value
