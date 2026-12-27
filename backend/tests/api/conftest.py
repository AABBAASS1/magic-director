"""Fixtures for HTTP API tests: an app wired with a fast clip provider and a planner spy."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.planning.fake import FakePlanner
from app.planning.schema import Brief, PlanResult, RouteResult
from app.providers.fake import FakeVideoProvider
from app.spend.gate import SpendGate


class SpyPlanner(FakePlanner):
    """FakePlanner that counts calls, to prove invalid requests never reach the planner."""

    def __init__(self) -> None:
        self.route_calls = 0
        self.plan_calls = 0

    def route(self, idea: str, *, run_id: str | None = None) -> RouteResult:
        self.route_calls += 1
        return super().route(idea, run_id=run_id)

    def plan(
        self, idea: str, brief: Brief, preset: str | None, *, run_id: str | None = None
    ) -> PlanResult:
        self.plan_calls += 1
        return super().plan(idea, brief, preset, run_id=run_id)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    # poll_interval=0: the fake provider finishes at once, so never sleep between polls.
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        media_dir=tmp_path / "media",
        # The flow of plans priced before there were several pictures. tests/previews covers
        # the default one.
        look_takes=1,
        shot_previews=False,
        poll_interval=0,
    )


@pytest.fixture
def planner() -> SpyPlanner:
    return SpyPlanner()


@pytest.fixture
def app(settings: Settings, planner: SpyPlanner, provider: FakeVideoProvider) -> FastAPI:
    application = create_app(settings)
    application.state.planner = planner
    application.state.gate = SpendGate(provider)  # the fast clip provider, one shared gate
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
