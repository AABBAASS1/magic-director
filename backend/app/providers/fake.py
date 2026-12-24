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


# Slow camera moves over the anchor frame, one per shot, so the shots don't look alike.
# Expressions for ffmpeg's zoompan: on = output frame number, n = frames in the clip.
MOVES = (
    ("1+0.12*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),  # push in on the centre
    ("1.12-0.12*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),  # pull back
    ("1.12", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),  # drift left to right
    ("1.12", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{n})"),  # tilt up
)


def move_for(shot_id: str) -> int:
    """Which camera move a shot gets. crc32, not hash(): str hash changes per process."""
    return zlib.crc32(shot_id.encode()) % len(MOVES)


def _anchor_video_input(image: str, width: int, height: int, seconds: int, shot_id: str) -> list[str]:
    """ffmpeg arguments that animate the anchor still: a slow push, pull, drift or tilt."""
    frames = seconds * FPS
    zoom, x, y = (part.format(n=frames) for part in MOVES[move_for(shot_id)])
    # Scale up first so the zoom moves smoothly instead of stepping a pixel at a time.
    graph = (
        f"scale={width * 2}:{height * 2}:flags=bicubic,"
        f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={FPS}"
    )
    return ["-loop", "1", "-i", image, "-vf", graph]


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], mix: float) -> tuple[int, int, int]:
    return (
        round(a[0] + (b[0] - a[0]) * mix),
        round(a[1] + (b[1] - a[1]) * mix),
        round(a[2] + (b[2] - a[2]) * mix),
    )


def anchor_png(prompt: str) -> bytes:
    """A real 360x640 PNG that reads as a first-frame placeholder: a dusk sky, a soft
    glowing horizon band and a dark subject silhouette (head and body) standing on the
    ground. The prompt shifts the sky hue and the subject's position, so the same prompt
    always gives the same picture.

    Standard library only (zlib + struct). crc32, not hash(): str hash changes per process.
    """
    width, height = ANCHOR_SIZE
    seed = zlib.crc32(prompt.encode())
    sky_top = (28 + seed % 24, 24 + (seed >> 8) % 20, 78 + (seed >> 16) % 40)
    sky_low = (196, 112 + (seed >> 4) % 30, 140 + (seed >> 12) % 40)
    glow = (252, 196, 150)
    ground = (22, 18, 40)
    ink = (10, 8, 22)  # the subject silhouette
    horizon = round(height * 0.62)
    band = round(height * 0.05)
    cx = width // 2 + (seed >> 20) % 41 - 20  # subject centre, nudged by the prompt
    head_y, head_r = round(height * 0.40), round(width * 0.085)
    body_top, body_half = head_y + head_r + 4, round(width * 0.16)
    rows = bytearray()
    for y in range(height):
        if y < horizon - band:
            base = _lerp(sky_top, sky_low, y / (horizon - band))
        elif y < horizon:  # the soft band: sky warms into a glow right at the horizon
            base = _lerp(sky_low, glow, (y - (horizon - band)) / band)
        else:  # ground fades from the glow's reflection into the dark
            base = _lerp(glow, ground, min(1.0, (y - horizon) / (band * 2)))
        row = bytearray()
        for x in range(width):
            dx = x - cx
            in_head = dx * dx + (y - head_y) ** 2 <= head_r * head_r
            # Shoulders round off at the top: the body is a block that narrows upward.
            narrow = max(0, (body_top + 18 - y)) if y < body_top + 18 else 0
            in_body = body_top <= y < horizon + band and abs(dx) <= body_half - narrow
            row += bytes(ink if in_head or in_body else base)
        rows += b"\x00" + row  # filter type 0, then the row's pixels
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
            # Image-to-video: animate the anchor frame, so every shot shows the same subject.
            # Without a usable anchor (legacy runs, tests) fall back to a test pattern.
            if spec.image_path and Path(spec.image_path).is_file():
                source = _anchor_video_input(spec.image_path, width, height, spec.seconds, spec.shot_id)
            else:
                source = [
                    "-f",
                    "lavfi",
                    "-i",
                    f"{pattern_for(spec.shot_id)}=size={width}x{height}:rate={FPS}",
                ]
            # -t (not the source's duration option): neither a looped still nor mandelbrot ends.
            command = [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-y",
                "-loglevel", "error",
                *source,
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
