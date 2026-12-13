"""Layer rules (CLAUDE.md: API -> services -> domain -> providers / persistence)."""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def imported_names(path: Path) -> set[str]:
    """Every 'module' and 'module.name' a file imports."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


def test_providers_never_import_the_persistence_layer() -> None:
    for path in (APP / "providers").glob("*.py"):
        assert not any(name.startswith("app.runs") for name in imported_names(path)), path


def test_the_api_layer_does_not_query_tables() -> None:
    names = imported_names(APP / "api" / "runs.py")
    assert "sqlmodel.select" not in names
    assert not {"app.runs.models.Job", "app.runs.models.ShotRow"} & names
