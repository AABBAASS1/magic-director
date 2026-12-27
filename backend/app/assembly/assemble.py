"""Join shot clips into one vertical MP4 with the bundled ffmpeg."""

import os
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

from app.media import VERTICAL_SIZES

FPS = 24


def _filter_graph(count: int, width: int, height: int) -> str:
    """Fill the target frame with every input (so concat sees identical streams), then join.

    Clips are asked for at 9:16 but come back a few pixels off; cropping that is invisible,
    padding it shows as black slivers.
    """
    prepared = [
        f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps={FPS}[v{i}]"
        for i in range(count)
    ]
    joined = "".join(f"[v{i}]" for i in range(count)) + f"concat=n={count}:v=1:a=0[out]"
    return ";".join([*prepared, joined])


def assemble(clips: list[Path], dest: Path, resolution: str) -> Path:
    """Concatenate clips in order into dest at the vertical size for `resolution`.

    Audio is ignored in Phase 1 (fake clips have none). Raises ValueError for an
    empty list or unknown resolution, RuntimeError (with ffmpeg's stderr) on failure.
    """
    if not clips:
        raise ValueError("assemble needs at least one clip")
    if resolution not in VERTICAL_SIZES:
        raise ValueError(f"unknown resolution: {resolution!r}")
    width, height = VERTICAL_SIZES[resolution]

    dest.parent.mkdir(parents=True, exist_ok=True)
    # Encode to a temp file beside dest, then rename, so dest is never half-written.
    fd, tmp_name = tempfile.mkstemp(dir=dest.parent, suffix=".mp4")
    os.close(fd)
    try:
        command = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error"]
        for clip in clips:
            command += ["-i", str(clip)]
        command += [
            "-filter_complex", _filter_graph(len(clips), width, height),
            "-map", "[out]",
            "-an",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-f", "mp4",
            tmp_name,
        ]  # fmt: skip
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed ({result.returncode}): {result.stderr.strip()}"
            )
        os.replace(tmp_name, dest)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return dest
