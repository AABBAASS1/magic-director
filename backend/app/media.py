"""Media facts shared by the fake provider, assembly, the check and the run view."""

import re
import subprocess
from functools import lru_cache

import imageio_ffmpeg

_DURATION = re.compile(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)")

# Vertical (Shorts) frame sizes as (width, height), keyed by resolution label.
VERTICAL_SIZES: dict[str, tuple[int, int]] = {
    "480p": (480, 854),
    "720p": (720, 1280),
    "1080p": (1080, 1920),
}


@lru_cache(maxsize=512)
def clip_seconds(path: str) -> float | None:
    """How long a finished clip really runs; None when the file can't be read.

    A model asked for 3 s answers with 3.04 s, so a plan's seconds point at the last frame of
    the shot before. Remembered per path: a clip's file is never written twice.
    """
    try:
        result = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", path],
            capture_output=True, timeout=30, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = _DURATION.search(result.stderr.decode("utf-8", "replace"))
    if found is None:
        return None
    hours, minutes, seconds = found.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
