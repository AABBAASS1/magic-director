"""FastAPI application factory."""

from pathlib import Path

from fastapi import FastAPI
from sqlmodel import Session

from app.config import Settings
from app.db import init_db, make_engine
from app.spend.gate import SpendGate


def _sqlite_parent_dir(database_url: str) -> Path | None:
    prefix = "sqlite:///"
    if database_url.startswith(prefix) and database_url != prefix + ":memory:":
        return Path(database_url[len(prefix) :]).parent
    return None


def create_app(settings: Settings) -> FastAPI:
    """Build the app from explicit settings so tests can pass their own."""
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    db_dir = _sqlite_parent_dir(settings.database_url)
    if db_dir is not None:
        db_dir.mkdir(parents=True, exist_ok=True)

    engine = make_engine(settings.database_url)
    init_db(engine)
    # Free credits held by jobs that a crash stopped before they reached the
    # provider. Runs before the app serves any request, so nothing can race it.
    with Session(engine) as session:
        SpendGate.reconcile(session)

    app = FastAPI(title="Imagine Engine")
    app.state.settings = settings
    app.state.engine = engine

    @app.get("/api/health")
    def health() -> dict[str, str | bool]:
        return {"status": "ok", "demo_mode": settings.demo_mode}

    return app
