"""FastAPI application factory."""

import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from app.api.runs import (
    build_service,
    install_error_handlers,
    router,
    schedule_render,
    upload_router,
)
from app.catalog.catalog import Catalog
from app.checks.brief_check import (
    BriefChecker,
    FakeBriefChecker,
    OpenRouterBriefChecker,
    check_factory,
)
from app.config import Settings
from app.db import init_db, make_engine
from app.llm.openrouter import OpenRouterClient
from app.planning.fake import FakePlanner
from app.planning.openrouter import OpenRouterPlanner
from app.planning.planner import Planner
from app.providers.fake import FakeVideoProvider
from app.runs.scheduler import RenderScheduler
from app.runs.service import PendingRender
from app.spend.gate import SpendGate


def _sqlite_parent_dir(database_url: str) -> Path | None:
    prefix = "sqlite:///"
    if database_url.startswith(prefix) and database_url != prefix + ":memory:":
        return Path(database_url[len(prefix) :]).parent
    return None


@asynccontextmanager
async def _resume_recovered_runs(app: FastAPI) -> AsyncIterator[None]:
    """Start the render passes recover_after_restart asked for, once the app is up.

    Each runs in its own thread through the scheduler, like a background task would,
    so startup doesn't wait for renders to finish.
    """
    passes: list[PendingRender] = app.state.recovered_passes
    for pending in passes:
        threading.Thread(
            target=schedule_render, args=(app, pending.run_id, pending.kind),
            name=f"resume-{pending.kind}-{pending.run_id[:8]}", daemon=True,
        ).start()
    try:
        yield
    finally:
        http_client: httpx.Client | None = getattr(app.state, "http_client", None)
        if http_client is not None:
            http_client.close()


def create_app(settings: Settings) -> FastAPI:
    """Build the app from explicit settings so tests can pass their own."""
    if not settings.demo_mode:
        raise RuntimeError(
            "DEMO_MODE=false needs the real Magic Hour provider, which arrives in Phase 3. "
            "Set DEMO_MODE=true in .env. The real planner already works in demo mode: "
            "an OPENROUTER_API_KEY in .env turns it on."
        )
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    db_dir = _sqlite_parent_dir(settings.database_url)
    if db_dir is not None:
        db_dir.mkdir(parents=True, exist_ok=True)

    engine = make_engine(settings.database_url)
    init_db(engine)

    app = FastAPI(title="Imagine Engine", lifespan=_resume_recovered_runs)
    app.state.settings = settings
    app.state.engine = engine
    # One of each, shared by every request. The SpendGate in particular must be a single
    # instance: it holds the per-run locks that keep concurrent renders under budget.
    catalog = Catalog.load()
    app.state.catalog = catalog
    planner: Planner
    checker_for_run: Callable[[str], BriefChecker]
    app.state.http_client = None
    if settings.llm_enabled:
        # The planner logs each LLM attempt in its own short session on this engine.
        http_client = httpx.Client()
        app.state.http_client = http_client  # closed on shutdown by the lifespan
        llm = OpenRouterClient(settings.openrouter_api_key.get_secret_value().strip(), http_client)
        planner = OpenRouterPlanner(llm, lambda: Session(engine), settings, catalog)

        def checker_for_run(run_id: str) -> BriefChecker:
            return OpenRouterBriefChecker(llm, lambda: Session(engine), settings, run_id)
    else:
        planner = FakePlanner()

        def checker_for_run(run_id: str) -> BriefChecker:
            return FakeBriefChecker()
    app.state.planner = planner
    app.state.check_factory = check_factory(checker_for_run)
    app.state.gate = SpendGate(FakeVideoProvider(catalog))
    # Also one per app: it keeps each run down to one render task at a time.
    app.state.scheduler = RenderScheduler()

    # Before the app serves any request, so nothing can race it: free credits held by
    # jobs a crash stopped before they reached the provider, then put runs caught
    # mid-render back into a state that can move on. Their passes start in the lifespan.
    with Session(engine) as session:
        SpendGate.reconcile(session)
        app.state.recovered_passes = build_service(app, session).recover_after_restart()

    @app.get("/api/health")
    def health() -> dict[str, str | bool | int]:
        # default_budget lets the Idea screen draw the cap a new run will start with.
        return {
            "status": "ok",
            "demo_mode": settings.demo_mode,
            "real_planner": settings.llm_enabled,
            "default_budget": settings.default_budget,
        }

    install_error_handlers(app)
    app.include_router(router)
    app.include_router(upload_router)
    # Rendered clips are served straight from disk, e.g. /api/media/<run_id>/<job_id>.mp4.
    app.mount("/api/media", StaticFiles(directory=settings.media_dir), name="media")
    return app
