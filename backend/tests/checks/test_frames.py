import struct
from pathlib import Path

import pytest

from app.catalog.catalog import Catalog
from app.checks.frames import FrameError, sample_frames
from app.providers.base import JobSpec
from app.providers.fake import FakeVideoProvider
from app.runs.models import JobKind


def jpeg_size(data: bytes) -> tuple[int, int]:
    """(width, height) from the first SOFn marker of a JPEG."""
    i = 2
    while i < len(data):
        assert data[i] == 0xFF
        marker = data[i + 1]
        (length,) = struct.unpack(">H", data[i + 2 : i + 4])
        if marker in (0xC0, 0xC1, 0xC2):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height
        i += 2 + length
    raise AssertionError("no SOF marker")


@pytest.fixture
def clip(tmp_path: Path) -> Path:
    provider = FakeVideoProvider(Catalog.load())
    spec = JobSpec(
        shot_id="shot-a",
        kind=JobKind.DRAFT,
        model="ltx-2.5",
        resolution="480p",
        seconds=2,
        prompt="a cat",
    )
    return provider.fetch(provider.submit(spec), tmp_path / "clip.mp4")


def test_three_jpegs_from_fake_clip(clip: Path) -> None:
    frames = sample_frames(clip)

    assert len(frames) == 3
    assert all(f.startswith(b"\xff\xd8") for f in frames)
    assert all(f.endswith(b"\xff\xd9") for f in frames)


def test_frames_are_scaled_down_keeping_aspect(clip: Path) -> None:
    for frame in sample_frames(clip, max_side=256):
        width, height = jpeg_size(frame)
        assert max(width, height) <= 256
        assert abs(width / height - 9 / 16) < 0.02


def test_frames_differ_across_the_clip(clip: Path) -> None:
    frames = sample_frames(clip)
    assert len(set(frames)) > 1


def test_unreadable_file_raises(tmp_path: Path) -> None:
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video at all")
    with pytest.raises(FrameError):
        sample_frames(junk)


def test_missing_and_empty_files_raise(tmp_path: Path) -> None:
    with pytest.raises(FrameError):
        sample_frames(tmp_path / "nope.mp4")
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    with pytest.raises(FrameError):
        sample_frames(empty)


def test_timeout_raises_frame_error(clip: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    def boom(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=1)

    monkeypatch.setattr(subprocess, "run", boom)
    with pytest.raises(FrameError, match="timed out"):
        sample_frames(clip)
