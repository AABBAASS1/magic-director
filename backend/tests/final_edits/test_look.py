"""The look: numbers in, a graded clip out. No credits, no network."""

import subprocess
from pathlib import Path

import imageio_ffmpeg
import pytest
from pydantic import ValidationError

from app.assembly.look import Look, apply_look


def pixel(clip: Path) -> tuple[float, float, float]:
    """The clip's average red, green and blue."""
    raw = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", str(clip), "-frames:v", "1",
         "-vf", "scale=32:32", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout
    return tuple(sum(raw[i::3]) / (len(raw) / 3) for i in range(3))  # type: ignore[return-value]


@pytest.fixture(scope="module")
def clip(tmp_path_factory: pytest.TempPathFactory) -> Path:
    dest = tmp_path_factory.mktemp("look") / "clip.mp4"
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i",
         "color=c=0xB07850:size=96x170:rate=24:duration=0.5", "-pix_fmt", "yuv420p", str(dest)],
        check=True,
    )
    return dest


def graded(clip: Path, tmp_path: Path, look: Look) -> tuple[float, float, float]:
    return pixel(apply_look(clip, tmp_path / "out.mp4", look))


def test_looks_add_up_and_stay_in_range() -> None:
    darker = Look(brightness=-20)
    assert darker.plus(Look(brightness=-20, warmth=10)) == Look(brightness=-40, warmth=10)
    assert Look(brightness=-90).plus(Look(brightness=-90)).brightness == -100
    assert Look(vignette=10).plus(Look(vignette=-50)).vignette == 0
    assert Look().is_neutral and not darker.is_neutral
    with pytest.raises(ValidationError):
        Look(brightness=-101)


@pytest.mark.parametrize("sign", [-1, 1])
def test_brightness_moves_every_channel_the_same_way(clip: Path, tmp_path: Path, sign: int) -> None:
    before = pixel(clip)
    after = graded(clip, tmp_path, Look(brightness=sign * 30))
    assert all((a - b) * sign > 5 for a, b in zip(after, before, strict=True))


def test_a_bit_darker_is_visible_but_not_black(clip: Path, tmp_path: Path) -> None:
    ratio = sum(graded(clip, tmp_path, Look(brightness=-20))) / sum(pixel(clip))
    assert 0.7 < ratio < 0.93


def test_no_colour_is_grey_and_warmth_adds_red(clip: Path, tmp_path: Path) -> None:
    grey = graded(clip, tmp_path, Look(saturation=-100))
    assert max(grey) - min(grey) < 4
    before, warm = pixel(clip), graded(clip, tmp_path, Look(warmth=50))
    assert warm[0] > before[0] + 3 and warm[2] < before[2] - 3


def test_every_extreme_is_a_filter_ffmpeg_accepts(clip: Path, tmp_path: Path) -> None:
    for value in (-100, 100):
        graded(clip, tmp_path, Look(brightness=value, contrast=value, saturation=value,
                                    warmth=value, vignette=max(value, 0)))
