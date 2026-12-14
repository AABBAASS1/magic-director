"""Free, offline provider for tests and demo mode. Renders real MP4s with the bundled ffmpeg."""

import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from uuid import uuid4

import imageio_ffmpeg

from app.catalog.catalog import Catalog
from app.job_kind import JobKind
from app.media import VERTICAL_SIZES
from app.providers.base import JobSpec, JobStatus

ANCHOR_SIZE = (360, 640)  # the fake anchor still: 9:16, small enough to write instantly
PATTERNS = ("testsrc2", "smptebars", "rgbtestsrc", "mandelbrot")
FPS = 24


def pattern_for(shot_id: str) -> str:
    """Pick a test pattern per shot. crc32, not hash(): str hash changes per process."""
    return PATTERNS[zlib.crc32(shot_id.encode()) % len(PATTERNS)]


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def anchor_png(prompt: str) -> bytes:
    """A real 360x640 PNG: a vertical gradient whose colours come from the prompt.

    Standard library only (zlib + struct). crc32, not hash(), so the same prompt always
    gives the same picture.
    """
    width, height = ANCHOR_SIZE
    seed = zlib.crc32(prompt.encode())
    top = bytes((60 + seed % 120, 40 + (seed >> 8) % 100, 120 + (seed >> 16) % 120))
    bottom = bytes((20 + (seed >> 24) % 60, 20, 60))
    rows = bytearray()
    for y in range(height):
        mix = y / (height - 1)
        pixel = bytes(round(a + (b - a) * mix) for a, b in zip(top, bottom, strict=True))
        rows += b"\x00" + pixel * width  # filter type 0, then the row's pixels
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
        + _png_chunk(b"IEND", b"")
    )


class FakeVideoProvider:
    """Succeeds instantly. fail_next / overcharge_next let tests simulate provider trouble."""

    def __init__(self, catalog: Catalog, *, fail_next: int = 0, overcharge_next: int = 0) -> None:
        self._catalog = catalog
        self.fail_next = fail_next  # number of upcoming polls that fail
        self.overcharge_next = overcharge_next  # extra credits on the next successful poll only
        self._jobs: dict[str, JobSpec] = {}
        # Every spec submitted, in order: tests read it to see what the engine really sent.
        self.submitted_specs: list[JobSpec] = []

    def quote(self, spec: JobSpec) -> int:
        if spec.kind == JobKind.ANCHOR:
            return self._catalog.image_cost(spec.model, spec.resolution)
        return self._catalog.cost(spec.model, spec.resolution, spec.seconds)

    def submit(self, spec: JobSpec) -> str:
        job_id = f"fake-{uuid4().hex}"
        self._jobs[job_id] = spec
        self.submitted_specs.append(spec)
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
        dest.parent.mkdir(parents=True, exist_ok=True)
        if spec.kind == JobKind.ANCHOR:
            dest.write_bytes(anchor_png(spec.prompt))
            return dest
        width, height = VERTICAL_SIZES[spec.resolution]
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
