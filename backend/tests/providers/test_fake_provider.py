import struct
import subprocess
from dataclasses import replace
from pathlib import Path

import imageio_ffmpeg
import pytest

from app.catalog.catalog import Catalog
from app.providers.base import JobSpec
from app.providers.fake import FakeVideoProvider
from app.runs.models import JobKind


@pytest.fixture
def catalog() -> Catalog:
    return Catalog.load()


def make_spec(seconds: int = 2, resolution: str = "480p", shot_id: str = "shot-1") -> JobSpec:
    return JobSpec(
        shot_id=shot_id,
        kind=JobKind.DRAFT,
        model="ltx-2.5",
        resolution=resolution,
        seconds=seconds,
        prompt="a cat",
    )


def test_quote_matches_catalog(catalog: Catalog) -> None:
    provider = FakeVideoProvider(catalog)
    assert provider.quote(make_spec()) == catalog.cost("ltx-2.5", "480p", 2)


def test_poll_succeeds_with_quote_charge(catalog: Catalog) -> None:
    provider = FakeVideoProvider(catalog)
    spec = make_spec()
    job_id = provider.submit(spec)
    assert job_id.startswith("fake-")
    status = provider.poll(job_id)
    assert status.state == "succeeded"
    assert status.credits_charged == provider.quote(spec)
    assert status.error is None


def test_fail_next_fails_once_then_succeeds(catalog: Catalog) -> None:
    provider = FakeVideoProvider(catalog, fail_next=1)
    job_id = provider.submit(make_spec())
    first = provider.poll(job_id)
    assert first.state == "failed"
    assert first.credits_charged is None
    assert first.error
    assert provider.poll(job_id).state == "succeeded"


def test_overcharge_next_charges_more(catalog: Catalog) -> None:
    provider = FakeVideoProvider(catalog, overcharge_next=10)
    spec = make_spec()
    job_id = provider.submit(spec)
    assert provider.poll(job_id).credits_charged == provider.quote(spec) + 10
    # The overcharge applies to one poll only.
    assert provider.poll(job_id).credits_charged == provider.quote(spec)


def test_fetch_writes_mp4_with_expected_duration(catalog: Catalog, tmp_path: Path) -> None:
    provider = FakeVideoProvider(catalog)
    job_id = provider.submit(make_spec(seconds=2))
    dest = tmp_path / "nested" / "clip.mp4"
    result = provider.fetch(job_id, dest)
    assert result == dest
    assert dest.exists()
    _frames, secs = imageio_ffmpeg.count_frames_and_secs(str(dest))
    assert secs == pytest.approx(2.0, abs=0.1)
    assert list(dest.parent.iterdir()) == [dest]  # no temp files left behind


def test_pattern_choice_is_stable_across_processes() -> None:
    from app.providers.fake import pattern_for

    assert pattern_for("shot-1") == pattern_for("shot-1")
    assert pattern_for("shot-1") in {"testsrc2", "smptebars", "rgbtestsrc", "mandelbrot"}


def test_unknown_job_id_raises(catalog: Catalog, tmp_path: Path) -> None:
    provider = FakeVideoProvider(catalog)
    with pytest.raises(KeyError):
        provider.poll("fake-nope")
    with pytest.raises(KeyError):
        provider.fetch("fake-nope", tmp_path / "x.mp4")


def test_first_frame_is_a_vertical_still_that_fits_the_idea() -> None:
    from app.providers.fake import first_frame

    can = first_frame("A 15-second ad for a cold-brew can")
    box = first_frame("An unboxing of wireless earbuds")
    assert can.startswith(b"\x89PNG\r\n\x1a\n")
    assert can != box
    width, height = struct.unpack(">II", can[16:24])
    assert width * 16 == height * 9


@pytest.mark.parametrize(
    ("prompt", "shot"),
    [
        ("Attention-grabbing opening shot, a mug", "opening"),
        ("The main subject in action, a mug", "middle"),
        # "in use" in the idea itself is not the fix: only the rewrite puts it in frame.
        ("The main subject in action, for: the product in use at a desk", "middle"),
        ("The main subject in action, a mug, the product in use clearly in frame, centred", "in_use"),
        ("Closing shot with a clear call to action, a mug", "closing"),
    ],
)
def test_the_prompt_picks_the_demo_clip(prompt: str, shot: str) -> None:
    from app.providers.fake import demo_shot

    assert demo_shot(prompt) == shot


def test_every_demo_clip_is_bundled() -> None:
    from app.providers.fake import DEMO_CLIPS

    for product in ("can", "box"):
        assert (DEMO_CLIPS / f"{product}_first_frame.png").is_file()
        for shot in ("opening", "middle", "in_use", "closing"):
            _frames, secs = imageio_ffmpeg.count_frames_and_secs(str(DEMO_CLIPS / f"{product}_{shot}.mp4"))
            assert secs == pytest.approx(4.0, abs=0.1)


def _mean_rgb(path: Path) -> tuple[float, float, float]:
    """Mean colour of the first frame of a video or image, decoded by the bundled ffmpeg."""
    reader = imageio_ffmpeg.read_frames(str(path))
    meta = next(reader)
    frame = next(reader)
    reader.close()
    width, height = meta["size"]
    pixels = width * height
    totals = [sum(frame[c::3]) for c in range(3)]
    return (totals[0] / pixels, totals[1] / pixels, totals[2] / pixels)


def _anchor_spec(image: Path | None, shot_id: str = "shot-2") -> JobSpec:
    return JobSpec(
        shot_id=shot_id,
        kind=JobKind.DRAFT,
        model="ltx-2.5",
        resolution="480p",
        seconds=2,
        prompt="a cat",
        image_path=str(image) if image else None,
    )


def _write_still(path: Path, colour: str) -> None:
    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi",
         "-i", f"color={colour}:size=360x640", "-frames:v", "1", str(path)],
        check=True,
    )  # fmt: skip


def test_fetch_uses_the_demo_clip_with_the_demo_first_frame(catalog: Catalog, tmp_path: Path) -> None:
    """The clip keeps the shot's own size and length, and a fixed shot looks different."""
    from app.media import VERTICAL_SIZES
    from app.providers.fake import first_frame

    prompt = "The main subject in action, for: a cold-brew can"
    anchor = tmp_path / "anchor.png"
    anchor.write_bytes(first_frame(prompt))
    provider = FakeVideoProvider(catalog)
    clips = []
    for text in (prompt, f"{prompt}, the product in use clearly in frame, centred and well lit"):
        spec = replace(_anchor_spec(anchor), prompt=text, seconds=3)
        dest = tmp_path / f"clip-{len(clips)}.mp4"
        provider.fetch(provider.submit(spec), dest)
        _frames, secs = imageio_ffmpeg.count_frames_and_secs(str(dest))
        assert secs == pytest.approx(3.0, abs=0.1)
        reader = imageio_ffmpeg.read_frames(str(dest))
        assert tuple(next(reader)["size"]) == VERTICAL_SIZES["480p"]
        reader.close()
        clips.append(dest.read_bytes())
    assert clips[0] != clips[1]


def test_fetch_animates_the_anchor_image(catalog: Catalog, tmp_path: Path) -> None:
    """Image-to-video in demo mode: the clip moves over the anchor frame, so every shot
    shows the same subject instead of a test pattern."""
    from app.media import VERTICAL_SIZES

    # A photo of the user's own: any still that is not the demo's first frame.
    anchor = tmp_path / "anchor.png"
    _write_still(anchor, "0x3366aa")
    provider = FakeVideoProvider(catalog)
    dest = tmp_path / "clip.mp4"
    provider.fetch(provider.submit(_anchor_spec(anchor)), dest)

    _frames, secs = imageio_ffmpeg.count_frames_and_secs(str(dest))
    assert secs == pytest.approx(2.0, abs=0.1)
    reader = imageio_ffmpeg.read_frames(str(dest))
    assert tuple(next(reader)["size"]) == VERTICAL_SIZES["480p"]
    reader.close()
    clip, still = _mean_rgb(dest), _mean_rgb(anchor)
    assert all(abs(a - b) < 30 for a, b in zip(clip, still, strict=True)), (clip, still)
    assert set(dest.parent.iterdir()) == {anchor, dest}  # no temp files left behind


def test_fetch_falls_back_to_a_pattern_when_the_anchor_is_missing(catalog: Catalog, tmp_path: Path) -> None:
    provider = FakeVideoProvider(catalog)
    dest = tmp_path / "clip.mp4"
    provider.fetch(provider.submit(_anchor_spec(tmp_path / "gone.png")), dest)
    _frames, secs = imageio_ffmpeg.count_frames_and_secs(str(dest))
    assert secs == pytest.approx(2.0, abs=0.1)
