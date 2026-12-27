"""Pictures inside a message to a vision model."""

import base64
import mimetypes
from pathlib import Path


def jpeg_part(data: bytes) -> dict[str, object]:
    return _part(data, "image/jpeg")


def image_part(path: Path) -> dict[str, object]:
    return _part(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "image/png")


def _part(data: bytes, mime: str) -> dict[str, object]:
    encoded = base64.b64encode(data).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}}
