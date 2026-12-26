"""The look of a clip as a few numbers, applied with ffmpeg on this computer: 0 credits.

A look is always applied to the clip as the provider made it. Changing "a bit darker" to
"darker still" adds two looks up and grades the original once, so quality never wears away.
"""

import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
from pydantic import BaseModel, ConfigDict, Field


class Look(BaseModel):
    """0 leaves a clip as it is; 100 is the strongest change either way."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    brightness: int = Field(default=0, ge=-100, le=100)
    contrast: int = Field(default=0, ge=-100, le=100)
    saturation: int = Field(default=0, ge=-100, le=100, description="-100 is black and white")
    warmth: int = Field(default=0, ge=-100, le=100, description="below 0 is cooler")
    vignette: int = Field(default=0, ge=-100, le=100, description="darker corners")

    @property
    def is_neutral(self) -> bool:
        return self == Look()

    def plus(self, other: "Look") -> "Look":
        """Both looks as one, kept in range. There is no such thing as a negative vignette:
        a request can take one away, but a clip can't have less than none."""
        def add(name: str, low: int = -100) -> int:
            total: int = getattr(self, name) + getattr(other, name)
            return max(low, min(100, total))

        return Look(brightness=add("brightness"), contrast=add("contrast"),
                    saturation=add("saturation"), warmth=add("warmth"), vignette=add("vignette", 0))


def look_filter(look: Look) -> str:
    """The ffmpeg filter chain for a look."""
    filters: list[str] = []
    # Darker scales the light down, as a camera would. Brighter lifts the mid-tones instead,
    # because scaling up would burn out the highlights.
    light = 1 + 0.007 * min(look.brightness, 0)
    warm = 0.002 * look.warmth
    if light != 1 or warm != 0:
        red, blue = light * (1 + warm), light * (1 - warm)
        filters.append(f"colorchannelmixer=rr={red:.3f}:gg={light:.3f}:bb={blue:.3f}")
    gamma = 1 + 0.01 * max(look.brightness, 0)
    contrast = 1 + 0.006 * look.contrast
    saturation = 1 + 0.01 * look.saturation
    if (gamma, contrast, saturation) != (1, 1, 1):
        filters.append(f"eq=gamma={gamma:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}")
    if look.vignette > 0:
        filters.append(f"vignette=angle={0.009 * look.vignette:.3f}")
    return ",".join(filters) or "null"


def apply_look(clip: Path, dest: Path, look: Look) -> Path:
    """Write clip with its look to dest. Raises RuntimeError with ffmpeg's words on failure."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, suffix=".mp4")
    os.close(fd)
    try:
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(clip),
            "-vf", look_filter(look),
            "-c:v", "libx264",
            "-crf", "16",  # near lossless: joining the clips encodes once more
            "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "-f", "mp4", tmp_name,
        ]  # fmt: skip
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg failed ({result.returncode}): {result.stderr.strip()}")
        os.replace(tmp_name, dest)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return dest
