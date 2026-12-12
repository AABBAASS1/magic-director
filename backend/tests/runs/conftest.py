"""Fixtures for RunService tests: fake planner, fake provider, temp DB and media folder."""

import shutil
from pathlib import Path

import pytest
from sqlmodel import Session

from app.catalog.catalog import Catalog
from app.config import Settings
from app.planning.fake import FakePlanner
from app.providers.base import JobSpec
from app.providers.fake import FakeVideoProvider
from app.runs.models import JobKind
from app.runs.service import RunService
from app.spend.gate import SpendGate


@pytest.fixture
def catalog() -> Catalog:
    return Catalog.load()


class QuickClipProvider(FakeVideoProvider):
    """FakeVideoProvider that copies one tiny pre-rendered clip instead of encoding a new one.

    Quotes, charges and failures are unchanged; only fetch is faster. Encoding 4 s of
    1080p per render made this test file take minutes. test_full_demo_flow still uses
    the real FakeVideoProvider so assembly is exercised on real-size clips.
    """

    def __init__(self, catalog: Catalog, clip: Path) -> None:
        super().__init__(catalog)
        self._clip = clip

    def fetch(self, provider_job_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self._clip, dest)
        return dest


@pytest.fixture(scope="session")
def tiny_clip(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A real 1-second 480p MP4, rendered once for the whole test session."""
    real = FakeVideoProvider(Catalog.load())
    spec = JobSpec(shot_id="tiny", kind=JobKind.DRAFT, model="ltx-2.5", resolution="480p",
                   seconds=1, prompt="tiny")
    return real.fetch(real.submit(spec), tmp_path_factory.mktemp("clips") / "tiny.mp4")


@pytest.fixture
def provider(catalog: Catalog, tiny_clip: Path) -> FakeVideoProvider:
    return QuickClipProvider(catalog, tiny_clip)


@pytest.fixture
def gate(provider: FakeVideoProvider) -> SpendGate:
    return SpendGate(provider)


@pytest.fixture
def service(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> RunService:
    return RunService(session, FakePlanner(), catalog, gate, settings)


@pytest.fixture
def media_dir(settings: Settings) -> Path:
    return settings.media_dir
