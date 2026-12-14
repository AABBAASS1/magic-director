"""Check a user's own anchor photo before anything is stored or priced.

The file's first bytes decide what it is, never its name or the type the browser claims:
a renamed .exe or a GIF must not get in. The size limit is checked on the bytes read.
"""

from typing import Literal

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"

UploadKind = Literal["png", "jpeg"]


class InvalidUpload(ValueError):
    """The upload is not a usable PNG or JPEG. The message is shown to the user (422)."""


def validate_upload(data: bytes, max_mb: int) -> UploadKind:
    """Return "png" or "jpeg", or raise InvalidUpload with a plain-words reason."""
    if not data:
        raise InvalidUpload("The file is empty.")
    if len(data) > max_mb * 1024 * 1024:
        raise InvalidUpload(f"The file is larger than {max_mb} MB.")
    if data.startswith(PNG_MAGIC):
        return "png"
    if data.startswith(JPEG_MAGIC):
        return "jpeg"
    raise InvalidUpload("The file must be a PNG or JPEG image.")
