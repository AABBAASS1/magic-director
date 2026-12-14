"""Shared fixtures. Every test gets its own temp database and media folder."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.catalog.catalog import Catalog
from app.config import Settings
from app.db import init_db, make_engine
from app.main import create_app
from app.providers.base import JobSpec
from app.providers.fake import FakeVideoProvider
from app.runs.models import JobKind
from app.spend.gate import SpendGate


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        media_dir=tmp_path / "media",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    """A session on a fresh SQLite file with every table created."""
    engine = make_engine(f"sqlite:///{tmp_path / 'session.db'}")
    init_db(engine)
    with Session(engine) as db_session:
        yield db_session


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
        if self._jobs[provider_job_id].kind == JobKind.ANCHOR:
            return super().fetch(provider_job_id, dest)  # a still image, not a clip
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
