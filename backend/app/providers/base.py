"""The seam between the engine and any video backend (fake today, Magic Hour in Phase 3)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from app.job_kind import JobKind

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
    # The image to start from: the anchor for a shot's picture, the shot's picture (or the
    # anchor) for a clip. None for the anchor itself.
    image_path: str | None = None
    aspect: str = "9:16"


@dataclass(frozen=True)
class JobStatus:
    """Provider's answer to a poll. credits_charged is only known once it succeeds."""

    state: JobState
    credits_charged: int | None
    error: str | None


class ProviderRejected(Exception):
    """Raise only when the provider definitely did not accept the job (no charge possible).

    SpendGate releases the job's credits on this error. Any other exception from
    ``submit`` (a timeout, a dropped connection) is treated as "maybe accepted",
    so the credits stay reserved until someone resolves the job.
    """


class VideoProvider(Protocol):
    def balance(self) -> int | None:
        """Credits left in the account, for free; None when there is no limit or no answer."""
        ...

    def quote(self, spec: JobSpec) -> int:
        """Credits this job will cost, before submitting."""
        ...

    def submit(self, spec: JobSpec) -> str:
        """Start the job and return the provider's job id.

        Raise ProviderRejected only when the job was certainly not accepted.
        """
        ...

    def poll(self, provider_job_id: str) -> JobStatus: ...

    def fetch(self, provider_job_id: str, dest: Path) -> Path:
        """Write the finished clip to dest and return dest."""
        ...
