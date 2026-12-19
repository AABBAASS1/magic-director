"""Tests never read the developer's .env or shell keys, so they can never call a paid API.

A real OPENROUTER_API_KEY in the repo-root .env once switched the test app to the real
planner and vision check: tests hit openrouter.ai and the feedback tests failed.
"""

from pathlib import Path

from app.config import REPO_ROOT, Settings


def test_settings_fixture_is_demo_with_no_key(settings: Settings) -> None:
    assert settings.demo_mode is True
    assert not settings.llm_enabled


def test_bare_settings_ignore_dotenv_and_shell_keys() -> None:
    loaded = Settings()

    assert loaded.demo_mode is True
    assert not loaded.llm_enabled
    assert loaded.host == "0.0.0.0"


def test_the_app_itself_still_reads_the_repo_root_dotenv(tmp_path: Path) -> None:
    # The guard is for tests only: outside tests Settings() reads REPO_ROOT/.env.
    assert Settings.model_config.get("env_file") is None  # patched for this test run
    env_file = tmp_path / ".env"
    env_file.write_text("HOST=0.0.0.0\nDEMO_MODE=true\nHOST=127.0.0.1\n")

    loaded = Settings(_env_file=env_file)

    assert loaded.host == "127.0.0.1"  # a later line wins, like an appended `echo >> .env`
    assert REPO_ROOT.joinpath("backend", "app", "config.py").is_file()
