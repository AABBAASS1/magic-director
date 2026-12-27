"""Magic Hour model catalog: credits per output second, allowed durations, audio extras.

The numbers live in catalog.json (copied from the Magic Hour models page) so a price
change is a data edit, not a code edit. All cost maths is plain integer arithmetic.
"""

import json
from pathlib import Path

from pydantic import BaseModel

# Resolutions from smallest to largest. Used only to break ties and to order output.
RESOLUTION_ORDER = ["360p", "480p", "720p", "1080p", "4k"]

# Next to this file, so it loads the same way from any working directory.
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"


class UnknownModel(KeyError):
    """Raised when a model id is not in the catalog."""


class DurationRange(BaseModel):
    """Any whole number of seconds from min to max, inclusive."""

    min: int
    max: int


class ModelSpec(BaseModel):
    id: str
    rates: dict[str, int]  # resolution -> credits per output second
    durations: list[int] | DurationRange
    # resolution -> extra credits per second when audio is on. Empty when audio is
    # included in the base rate or not supported. Phase 1 does not apply it.
    audio_extra: dict[str, int]
    free_plan: bool
    # Can animate a still image. Shots render image-to-video from the anchor, so the
    # planner only picks models where this is true.
    image_to_video: bool = False

    def allows_duration(self, seconds: int) -> bool:
        if isinstance(self.durations, DurationRange):
            return self.durations.min <= seconds <= self.durations.max
        return seconds in self.durations


class ImageCatalog(BaseModel):
    """Still-image prices, credits per image by size: {"z-image-turbo": {"640px": 5}}."""

    source: str
    retrieved: str
    models: dict[str, dict[str, int]]
    # Models that redraw a given image from a prompt.
    edits: dict[str, dict[str, int]]


class Catalog(BaseModel):
    source: str
    retrieved: str
    models: list[ModelSpec]
    images: ImageCatalog

    @classmethod
    def load(cls, path: Path | None = None) -> "Catalog":
        file_path = path if path is not None else DEFAULT_CATALOG_PATH
        return cls.model_validate(json.loads(file_path.read_text()))

    def restricted_to(self, model_ids: list[str]) -> "Catalog":
        """The same catalog with only these video models. Raises UnknownModel for a bad id."""
        return self.model_copy(update={"models": [self.get(model_id) for model_id in model_ids]})

    def get(self, model_id: str) -> ModelSpec:
        for spec in self.models:
            if spec.id == model_id:
                return spec
        raise UnknownModel(model_id)

    def cost(self, model_id: str, resolution: str, seconds: int) -> int:
        """Credits for one clip: rate x seconds. Rejects anything the model can't do."""
        spec = self.get(model_id)
        if resolution not in spec.rates:
            raise ValueError(
                f"{model_id} does not support {resolution}; "
                f"choose from {sorted(spec.rates, key=_resolution_rank)}"
            )
        if not spec.allows_duration(seconds):
            raise ValueError(f"{model_id} does not support {seconds}s clips")
        return spec.rates[resolution] * seconds

    def image_cost(self, model_id: str, size: str) -> int:
        """Credits for one still image, made from words or from another image."""
        every = {**self.images.models, **self.images.edits}
        if model_id not in every:
            raise UnknownModel(model_id)
        prices = every[model_id]
        if size not in prices:
            raise ValueError(
                f"{model_id} does not support {size}; choose from {sorted(prices)}"
            )
        return prices[size]

    def cheapest_image(self) -> tuple[str, str, int]:
        """(model, size, credits) of the cheapest still image: the anchor's price."""
        return _cheapest(self.images.models)

    def cheapest_edit(self) -> tuple[str, str, int]:
        """(model, size, credits) of the cheapest image edit: a shot picture's price."""
        return _cheapest(self.images.edits)

    def lowest_resolution(self, model_id: str) -> str:
        """The cheapest resolution for the model (lowest rate)."""
        spec = self.get(model_id)
        return min(spec.rates, key=lambda res: (spec.rates[res], _resolution_rank(res)))


def _cheapest(models: dict[str, dict[str, int]]) -> tuple[str, str, int]:
    return min(
        ((model, size, credits)
         for model, prices in models.items()
         for size, credits in prices.items()),
        key=lambda option: (option[2], option[0], option[1]),
    )


def _resolution_rank(resolution: str) -> int:
    return RESOLUTION_ORDER.index(resolution)
