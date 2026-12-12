"""Fixtures for RunService tests. catalog, provider and gate live in tests/conftest.py."""

from pathlib import Path

import pytest
from sqlmodel import Session

from app.catalog.catalog import Catalog
from app.config import Settings
from app.planning.fake import FakePlanner
from app.runs.service import RunService
from app.spend.gate import SpendGate


@pytest.fixture
def service(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> RunService:
    return RunService(session, FakePlanner(), catalog, gate, settings)


@pytest.fixture
def media_dir(settings: Settings) -> Path:
    return settings.media_dir
