"""Free, offline provider for tests and demo mode. Renders real MP4s with the bundled ffmpeg."""

import os
import subprocess
import tempfile
import zlib
from pathlib import Path
from uuid import uuid4

import imageio_ffmpeg

from app.catalog.catalog import Catalog
from app.job_kind import IMAGE_KINDS, JobKind
from app.media import VERTICAL_SIZES
from app.providers.base import JobSpec, JobStatus

# Clips of a fictional product, rendered by scripts/demo-clips. Not real provider output.
DEMO_CLIPS = Path(__file__).parent / "demo_clips"
DEMO_CLIP_SECONDS = 4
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


def demo_product(prompt: str) -> str:
    """Which demo set an idea gets: the cold-brew can, or a plain box for everything else."""
    lowered = prompt.lower()
    return "can" if "cold brew" in lowered or "cold-brew" in lowered else "box"


def demo_shot(prompt: str) -> str:
    """Which demo clip a shot's prompt gets. The scripted planner's words pick it, so the
    middle shot only shows the product in use once a fix asks for it."""
    lowered = prompt.lower()
    if "the product in use clearly in frame" in lowered:
        return "in_use"
    if "opening shot" in lowered:
        return "opening"
    if "closing shot" in lowered:
        return "closing"
    return "middle"


def first_frame(prompt: str) -> bytes:
    """The demo's still for this idea, bundled with the app. The framing the engine asks for
    picks which one, so the takes to choose from really differ."""
    lowered = prompt.lower()
    name = "first_frame"
    if "framing: close-up" in lowered:
        name = "opening"
    elif "framing: wide" in lowered:
        name = "closing"
    elif "framing: low angle" in lowered:
        name = "in_use"
    return (DEMO_CLIPS / f"{demo_product(prompt)}_{name}.png").read_bytes()


def _bundled_product(image: Path) -> str | None:
    """Which demo set a still came from; None for the user's own photo."""
    data = image.read_bytes()
    for still in DEMO_CLIPS.glob("*.png"):
        if still.read_bytes() == data:
            return still.name.split("_")[0]
    return None


def _demo_clip(spec: JobSpec) -> Path | None:
    """The bundled clip for this shot, if it starts from one of the demo's own stills.
    With the user's own photo there is no clip of it, so the photo itself is animated."""
    if spec.image_path is None or not Path(spec.image_path).is_file():
        return None
    product = _bundled_product(Path(spec.image_path))
    return DEMO_CLIPS / f"{product}_{demo_shot(spec.prompt)}.mp4" if product else None


def _demo_still(spec: JobSpec) -> bytes:
    """A shot's picture: the bundled one, or the user's own photo unchanged."""
    if spec.image_path is None or not Path(spec.image_path).is_file():
        return first_frame(spec.prompt)
    product = _bundled_product(Path(spec.image_path))
    if product is None:
        return Path(spec.image_path).read_bytes()
    return (DEMO_CLIPS / f"{product}_{demo_shot(spec.prompt)}.png").read_bytes()


def _demo_clip_input(clip: Path, width: int, height: int, seconds: int) -> list[str]:
    """ffmpeg arguments that fit a bundled clip to the shot's size and length."""
    stretch = f"setpts=PTS*{seconds / DEMO_CLIP_SECONDS:g},fps={FPS}"
    graph = f"{stretch},scale={width}:{height}:flags=bicubic,setsar=1"
    return ["-i", str(clip), "-vf", graph]


class FakeVideoProvider:
    """Succeeds instantly. fail_next / overcharge_next let tests simulate provider trouble."""

    def __init__(self, catalog: Catalog, *, fail_next: int = 0, overcharge_next: int = 0) -> None:
        self._catalog = catalog
        self.fail_next = fail_next  # number of upcoming polls that fail
        self.overcharge_next = overcharge_next  # extra credits on the next successful poll only
        self._jobs: dict[str, JobSpec] = {}
        # Every spec submitted, in order: tests read it to see what the engine really sent.
        self.submitted_specs: list[JobSpec] = []

    def balance(self) -> int | None:
        return None  # nothing real is charged

    def quote(self, spec: JobSpec) -> int:
        if spec.kind in IMAGE_KINDS:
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
            dest.write_bytes(first_frame(spec.prompt))
            return dest
        if spec.kind == JobKind.STILL:
            dest.write_bytes(_demo_still(spec))
            return dest
        width, height = VERTICAL_SIZES[spec.resolution]
        # Render to a temp file beside dest, then rename, so dest is never half-written.
        fd, tmp_name = tempfile.mkstemp(dir=dest.parent, suffix=".mp4")
        os.close(fd)
        try:
            # The demo's own first frame has clips to go with it. The user's photo is animated
            # instead, so every shot shows it. Without a usable anchor (legacy runs, tests)
            # fall back to a test pattern.
            if clip := _demo_clip(spec):
                source = _demo_clip_input(clip, width, height, spec.seconds)
            elif spec.image_path and Path(spec.image_path).is_file():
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
