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
from app.catalog.catalog import Catalog, UnknownModel
from app.checks.brief_check import (
    BriefChecker,
    FakeBriefChecker,
    OpenRouterBriefChecker,
    check_factory,
)
from app.checks.picture_check import OpenRouterPictureChecker
from app.config import Settings
from app.db import init_db, make_engine
from app.llm.openrouter import OpenRouterClient
from app.planning.fake import FakePlanner
from app.planning.openrouter import OpenRouterPlanner
from app.planning.planner import Planner
from app.providers.base import VideoProvider
from app.providers.fake import FakeVideoProvider
from app.providers.magic_hour import MagicHourProvider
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
        for name in ("http_client", "video_http_client"):
            http_client: httpx.Client | None = getattr(app.state, name, None)
            if http_client is not None:
                http_client.close()


def _catalog_for(settings: Settings) -> Catalog:
    """The full catalog in demo mode; with real video, only the models the owner allowed.

    Raises RuntimeError when real video is asked for without what it needs to be safe.
    """
    catalog = Catalog.load()
    if settings.demo_mode:
        return catalog
    if not settings.magic_hour_key:
        raise RuntimeError(
            "DEMO_MODE=false makes real videos, so it needs MAGIC_HOUR_API_KEY in .env. "
            "Set DEMO_MODE=true to use the free demo provider."
        )
    if settings.host not in ("127.0.0.1", "localhost"):
        raise RuntimeError(
            "DEMO_MODE=false spends real credits and this app has no login, so anyone on your "
            "network could spend them. Set HOST=127.0.0.1 in .env."
        )
    try:
        allowed = catalog.restricted_to(settings.video_model_ids)
    except UnknownModel as error:
        raise RuntimeError(f"VIDEO_MODELS has a model that is not in the catalog: {error}") from error
    if not allowed.models:
        raise RuntimeError("VIDEO_MODELS is empty; list at least one model, e.g. ltx-2.5")
    return allowed


def _video_provider(app: FastAPI, settings: Settings, catalog: Catalog) -> VideoProvider:
    if settings.demo_mode:
        return FakeVideoProvider(catalog)
    app.state.video_http_client = httpx.Client()  # closed on shutdown by the lifespan
    return MagicHourProvider(settings.magic_hour_key, app.state.video_http_client)


def create_app(settings: Settings) -> FastAPI:
    """Build the app from explicit settings so tests can pass their own."""
    catalog = _catalog_for(settings)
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
    app.state.catalog = catalog
    planner: Planner
    checker_for_run: Callable[[str], BriefChecker]
    app.state.http_client = None
    app.state.check_factory = None
    app.state.picture_checker = None
    if settings.llm_enabled:
        # The planner logs each LLM attempt in its own short session on this engine.
        http_client = httpx.Client()
        app.state.http_client = http_client  # closed on shutdown by the lifespan
        llm = OpenRouterClient(settings.openrouter_api_key.get_secret_value().strip(), http_client)
        planner = OpenRouterPlanner(llm, lambda: Session(engine), settings, catalog)

        def checker_for_run(run_id: str) -> BriefChecker:
            return OpenRouterBriefChecker(llm, lambda: Session(engine), settings, run_id)
        app.state.check_factory = check_factory(checker_for_run)
        app.state.picture_checker = OpenRouterPictureChecker(
            llm, lambda: Session(engine), settings)
    elif settings.demo_mode:
        planner = FakePlanner()

        def checker_for_run(run_id: str) -> BriefChecker:
            return FakeBriefChecker()
        app.state.check_factory = check_factory(checker_for_run)
    else:
        # Real video, scripted planner. The scripted checker always flags shot 2, which would
        # be a lie about a real clip, so drafts say "Not checked" instead.
        planner = FakePlanner(key_model=catalog.models[0].id, simple_model=catalog.models[-1].id)
    app.state.planner = planner
    app.state.gate = SpendGate(_video_provider(app, settings, catalog))
    # When each idea now being planned was sent, by run id; only for its progress estimate.
    app.state.planning = {}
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
