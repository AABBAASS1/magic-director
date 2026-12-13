"""FastAPI application factory."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from app.api.runs import install_error_handlers, router
from app.catalog.catalog import Catalog
from app.config import Settings
from app.db import init_db, make_engine
from app.planning.fake import FakePlanner
from app.providers.fake import FakeVideoProvider
from app.runs.scheduler import RenderScheduler
from app.spend.gate import SpendGate


def _sqlite_parent_dir(database_url: str) -> Path | None:
    prefix = "sqlite:///"
    if database_url.startswith(prefix) and database_url != prefix + ":memory:":
        return Path(database_url[len(prefix) :]).parent
    return None


def create_app(settings: Settings) -> FastAPI:
    """Build the app from explicit settings so tests can pass their own."""
    if not settings.demo_mode:
        raise RuntimeError("Real providers arrive in Phase 2/3; set DEMO_MODE=true")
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
    # One of each, shared by every request. The SpendGate in particular must be a single
    # instance: it holds the per-run locks that keep concurrent renders under budget.
    catalog = Catalog.load()
    app.state.catalog = catalog
    app.state.planner = FakePlanner()
    app.state.gate = SpendGate(FakeVideoProvider(catalog))
    # Also one per app: it keeps each run down to one render task at a time.
    app.state.scheduler = RenderScheduler()

    @app.get("/api/health")
    def health() -> dict[str, str | bool | int]:
        # default_budget lets the Idea screen draw the cap a new run will start with.
        return {
            "status": "ok",
            "demo_mode": settings.demo_mode,
            "default_budget": settings.default_budget,
        }

    install_error_handlers(app)
    app.include_router(router)
    # Rendered clips are served straight from disk, e.g. /api/media/<run_id>/<job_id>.mp4.
    app.mount("/api/media", StaticFiles(directory=settings.media_dir), name="media")
    return app
