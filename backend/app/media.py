"""Media constants shared by the fake provider and assembly."""

# Vertical (Shorts) frame sizes as (width, height), keyed by resolution label.
VERTICAL_SIZES: dict[str, tuple[int, int]] = {
    "480p": (480, 854),
    "720p": (720, 1280),
    "1080p": (1080, 1920),
}
