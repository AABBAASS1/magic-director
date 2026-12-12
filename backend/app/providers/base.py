"""The seam between the engine and any video backend (fake today, Magic Hour in Phase 3)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from app.runs.models import JobKind

JobState = Literal["queued", "running", "succeeded", "failed"]


@dataclass(frozen=True)
class JobSpec:
    """Everything a provider needs to price and render one clip."""

    shot_id: str
    kind: JobKind
    model: str
    resolution: str
    seconds: int
    prompt: str


@dataclass(frozen=True)
class JobStatus:
    """Provider's answer to a poll. credits_charged is only known once it succeeds."""

    state: JobState
    credits_charged: int | None
    error: str | None


class VideoProvider(Protocol):
    def quote(self, spec: JobSpec) -> int:
        """Credits this job will cost, before submitting."""
        ...

    def submit(self, spec: JobSpec) -> str:
        """Start the job and return the provider's job id."""
        ...

    def poll(self, provider_job_id: str) -> JobStatus: ...

    def fetch(self, provider_job_id: str, dest: Path) -> Path:
        """Write the finished clip to dest and return dest."""
        ...
