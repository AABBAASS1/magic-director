"""Guards .env.example against drifting from the Settings class."""

import re

from app.config import REPO_ROOT, Settings


def test_env_example_lists_every_setting() -> None:
    text = (REPO_ROOT / ".env.example").read_text()
    # A variable counts if it appears as `NAME=` or as a commented-out `# NAME=` line.
    listed = set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]*)=", text, flags=re.MULTILINE))
    missing = {name.upper() for name in Settings.model_fields} - listed
    assert not missing, f".env.example is missing: {sorted(missing)}"
