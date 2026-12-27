import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
import pytest

from app.assembly.assemble import assemble
from app.catalog.catalog import Catalog
from app.providers.base import JobSpec
from app.providers.fake import FakeVideoProvider
from app.runs.models import JobKind


def make_clip(
    provider: FakeVideoProvider, dest: Path, shot_id: str, resolution: str
) -> Path:
    spec = JobSpec(
        shot_id=shot_id,
        kind=JobKind.DRAFT,
        model="ltx-2.5",
        resolution=resolution,
        seconds=1,
        prompt="a cat",
    )
    return provider.fetch(provider.submit(spec), dest)


def probe(path: Path) -> tuple[float, str]:
    """Return (duration seconds, WxH) by parsing `ffmpeg -i` stderr."""
    result = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    duration = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", result.stderr)
    size = re.search(r"Video: .*?, (\d{3,5}x\d{3,5})", result.stderr)
    assert duration and size, result.stderr
    h, m, s = duration.groups()
    return int(h) * 3600 + int(m) * 60 + float(s), size.group(1)


def test_assembles_two_clips_into_one(tmp_path: Path) -> None:
    provider = FakeVideoProvider(Catalog.load())
    clips = [
        make_clip(provider, tmp_path / "a.mp4", "shot-a", "480p"),
        make_clip(provider, tmp_path / "b.mp4", "shot-b", "720p"),
    ]
    dest = tmp_path / "out" / "final.mp4"

    result = assemble(clips, dest, "1080p")

    assert result == dest
    duration, size = probe(dest)
    assert duration == pytest.approx(2.0, abs=0.15)
    assert size == "1080x1920"
    assert [p.name for p in dest.parent.iterdir()] == ["final.mp4"]  # no temp leftovers


def test_empty_list_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        assemble([], tmp_path / "final.mp4", "1080p")


def test_unknown_resolution_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        assemble([tmp_path / "a.mp4"], tmp_path / "final.mp4", "4k")


def test_ffmpeg_failure_raises_runtime_error(tmp_path: Path) -> None:
    missing = tmp_path / "missing.mp4"
    with pytest.raises(RuntimeError):
        assemble([missing], tmp_path / "final.mp4", "480p")
    assert not (tmp_path / "final.mp4").exists()
    assert list(tmp_path.glob("*.mp4")) == []
def test_a_slightly_narrow_clip_fills_the_frame(tmp_path: Path) -> None:
    """Magic Hour's 480p clips are 474x864: padding them left black slivers at the sides."""
    clip = tmp_path / "narrow.mp4"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "color=white:s=474x864:d=0.5", str(clip)],
        check=True,
    )
    final = assemble([clip], tmp_path / "final.mp4", "480p")
    edge = subprocess.run(
        [ffmpeg, "-loglevel", "error", "-i", str(final), "-frames:v", "1",
         "-vf", "crop=2:ih:0:0", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    assert min(edge) > 200
