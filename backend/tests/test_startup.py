"""What `python -m app` prints before uvicorn starts, so a wrong .env is easy to spot."""

from pydantic import SecretStr

from app.__main__ import startup_lines
from app.config import Settings


def test_says_where_it_listens_and_which_parts_are_real() -> None:
    lines = startup_lines(Settings(host="127.0.0.1", backend_port=8123), environ={})

    assert lines[0] == "Imagine Engine API on http://127.0.0.1:8123"
    assert "Planner: demo (no OPENROUTER_API_KEY)" in lines[1]
    assert "Videos: demo, nothing is charged" in lines[1]


def test_real_planner_is_named_without_showing_the_key() -> None:
    keyed = Settings(openrouter_api_key=SecretStr("sk-or-secret"))

    text = "\n".join(startup_lines(keyed, environ={}))

    assert "Planner: real (OpenRouter" in text
    assert "sk-or" not in text


def test_warns_when_a_shell_variable_overrides_dotenv() -> None:
    lines = startup_lines(Settings(host="0.0.0.0"), environ={"HOST": "0.0.0.0", "PATH": "/bin"})

    warning = [line for line in lines if "HOST" in line]
    assert warning == [
        "Note: HOST is set in your shell, and the shell wins over .env. "
        "Run `unset HOST` and start again to use the .env value."
    ]
