"""Fixtures for anchor tests. catalog, provider, gate and session live in tests/conftest.py."""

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
