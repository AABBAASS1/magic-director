"""Application settings, read from environment variables and the repo-root .env."""

from pathlib import Path
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> parents[2] is the repo root. Resolving from this file
# (not the working directory) means the same .env is found however we start the app.
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    host: str = "0.0.0.0"
    backend_port: int = 8000
    frontend_port: int = 5173
    demo_mode: bool = True

    database_url: str = f"sqlite:///{DEFAULT_DATA_DIR / 'imagine.db'}"
    media_dir: Path = DEFAULT_DATA_DIR / "media"

    # Seconds between provider polls while a render runs; tests set 0.
    poll_interval: float = 0.5

    default_budget: int = 2500
    reroll_rate: float = 0.5
    reroll_min_runs: int = 10
    default_final_resolution: str = "1080p"

    @field_validator("database_url", "media_dir", mode="before")
    @classmethod
    def blank_means_default(cls, value: Any, info: Any) -> Any:
        """A blank `DATABASE_URL=` line in .env should use the default, not fail."""
        if isinstance(value, str) and value.strip() == "":
            return cls.model_fields[info.field_name].default
        return value
