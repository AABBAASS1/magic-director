"""Free, offline provider for tests and demo mode. Renders real MP4s with the bundled ffmpeg."""

import os
import subprocess
import tempfile
import zlib
from pathlib import Path
from uuid import uuid4

import imageio_ffmpeg

from app.catalog.catalog import Catalog
from app.providers.base import JobSpec, JobStatus

PATTERNS = ("testsrc2", "smptebars", "rgbtestsrc", "mandelbrot")
# Vertical (Shorts) frame sizes as WxH.
SIZES = {"480p": (480, 854), "720p": (720, 1280), "1080p": (1080, 1920)}
FPS = 24


def pattern_for(shot_id: str) -> str:
    """Pick a test pattern per shot. crc32, not hash(): str hash changes per process."""
    return PATTERNS[zlib.crc32(shot_id.encode()) % len(PATTERNS)]


class FakeVideoProvider:
    """Succeeds instantly. fail_next / overcharge_next let tests simulate provider trouble."""

    def __init__(self, catalog: Catalog, *, fail_next: int = 0, overcharge_next: int = 0) -> None:
        self._catalog = catalog
        self.fail_next = fail_next  # number of upcoming polls that fail
        self.overcharge_next = overcharge_next  # extra credits on the next successful poll only
        self._jobs: dict[str, JobSpec] = {}

    def quote(self, spec: JobSpec) -> int:
        return self._catalog.cost(spec.model, spec.resolution, spec.seconds)

    def submit(self, spec: JobSpec) -> str:
        job_id = f"fake-{uuid4().hex}"
        self._jobs[job_id] = spec
        return job_id

    def poll(self, provider_job_id: str) -> JobStatus:
        spec = self._jobs[provider_job_id]  # KeyError for unknown ids
        if self.fail_next > 0:
            self.fail_next -= 1
            return JobStatus(state="failed", credits_charged=None, error="fake provider failure")
        charge = self.quote(spec) + self.overcharge_next
        self.overcharge_next = 0
        return JobStatus(state="succeeded", credits_charged=charge, error=None)

    def fetch(self, provider_job_id: str, dest: Path) -> Path:
        spec = self._jobs[provider_job_id]  # KeyError for unknown ids
        width, height = SIZES[spec.resolution]
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Render to a temp file beside dest, then rename, so dest is never half-written.
        fd, tmp_name = tempfile.mkstemp(dir=dest.parent, suffix=".mp4")
        os.close(fd)
        try:
            # -t (not the source's duration option) because mandelbrot has no duration.
            command = [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-y",
                "-loglevel", "error",
                "-f", "lavfi",
                "-i", f"{pattern_for(spec.shot_id)}=size={width}x{height}:rate={FPS}",
                "-t", str(spec.seconds),
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-f", "mp4",
                tmp_name,
            ]  # fmt: skip
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"ffmpeg failed ({result.returncode}): {result.stderr.strip()}")
            os.replace(tmp_name, dest)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        return dest
