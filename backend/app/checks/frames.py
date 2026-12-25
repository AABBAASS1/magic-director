"""Sample a few still frames from a video clip for the vision on-brief check."""

import re
import subprocess
from pathlib import Path

import imageio_ffmpeg

TIMEOUT_SECONDS = 30
FRACTIONS = (0.05, 0.5, 0.95)
_DURATION = re.compile(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)")


class FrameError(Exception):
    """The video could not be read or a frame could not be extracted."""


def _run(command: list[str]) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(command, capture_output=True, timeout=TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired as exc:
        raise FrameError(f"ffmpeg timed out after {TIMEOUT_SECONDS}s") from exc
    except OSError as exc:
        raise FrameError(f"could not run ffmpeg: {exc}") from exc


def _duration_seconds(ffmpeg: str, video: Path) -> float:
    """Read the duration from `ffmpeg -i` stderr (ffprobe is not bundled)."""
    result = _run([ffmpeg, "-hide_banner", "-i", str(video)])
    match = _DURATION.search(result.stderr.decode("utf-8", "replace"))
    if match is None:
        raise FrameError(f"unreadable video: {video.name}")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if duration <= 0:
        raise FrameError(f"video has no duration: {video.name}")
    return duration


def sample_frames(video: Path, count: int = 3, max_side: int = 768) -> list[bytes]:
    """Return `count` JPEG frames spread from 5% to 95% of the clip's duration.

    Each frame is scaled so its longest side is at most `max_side` (aspect kept).
    Raises FrameError for a missing, empty or unreadable file, or on ffmpeg timeout.
    """
    if count < 1 or max_side < 1:
        raise ValueError("count and max_side must be at least 1")
    if not video.is_file() or video.stat().st_size == 0:
        raise FrameError(f"video missing or empty: {video.name}")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    duration = _duration_seconds(ffmpeg, video)
    if count == 1:
        fractions: tuple[float, ...] = (0.5,)
    else:
        step = (FRACTIONS[-1] - FRACTIONS[0]) / (count - 1)
        fractions = tuple(FRACTIONS[0] + step * i for i in range(count))
    scale = (
        f"scale='if(gt(iw,ih),min({max_side},iw),-2)':'if(gt(iw,ih),-2,min({max_side},ih))'"
    )
    frames: list[bytes] = []
    for fraction in fractions:
        # Seek slightly inside the clip so the 95% frame still exists.
        at = min(duration * fraction, max(duration - 0.05, 0.0))
        result = _run([
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-ss", f"{at:.3f}", "-i", str(video),
            "-frames:v", "1", "-vf", scale,
            "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "3", "pipe:1",
        ])  # fmt: skip
        if result.returncode != 0 or not result.stdout.startswith(b"\xff\xd8"):
            err = result.stderr.decode("utf-8", "replace").strip()
            raise FrameError(f"could not extract a frame at {at:.2f}s: {err}")
        frames.append(result.stdout)
    return frames
