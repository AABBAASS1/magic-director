import pytest

from app.catalog.catalog import Catalog, DurationRange, UnknownModel

EXPECTED_IDS = {
    "ltx-2.5", "minimax-h3", "wan-2.2", "gemini-omni-1.2", "wan-3.0",
    "kling-2.6", "kling-4.0", "kling-3.0", "veo3.1-lite", "veo3.1",
    "seedance-1.5", "seedance-2.0-mini", "seedance-2.0-fast", "seedance-2.0",
    "seedance-2.5",
}  # fmt: skip


@pytest.fixture
def catalog() -> Catalog:
    return Catalog.load()


def test_images_section_prices_the_anchor(catalog: Catalog) -> None:
    assert catalog.images.retrieved == "2026-12-14"
    assert catalog.images.source
    assert catalog.image_cost("z-image-turbo", "640px") == 5
    assert catalog.cheapest_image() == ("z-image-turbo", "640px", 5)
    with pytest.raises(UnknownModel):
        catalog.image_cost("nope", "640px")
    with pytest.raises(ValueError):
        catalog.image_cost("z-image-turbo", "4k")


def test_video_models_are_marked_image_to_video(catalog: Catalog) -> None:
    assert all(spec.image_to_video for spec in catalog.models)


def test_cost_ltx_480p_5s(catalog: Catalog) -> None:
    assert catalog.cost("ltx-2.5", "480p", 5) == 120


def test_cost_ltx_1080p_5s(catalog: Catalog) -> None:
    assert catalog.cost("ltx-2.5", "1080p", 5) == 360


def test_lowest_resolution_kling_26_is_720p(catalog: Catalog) -> None:
    assert catalog.lowest_resolution("kling-2.6") == "720p"


def test_lowest_resolution_gemini_is_360p(catalog: Catalog) -> None:
    assert catalog.lowest_resolution("gemini-omni-1.2") == "360p"


def test_unsupported_resolution_raises(catalog: Catalog) -> None:
    with pytest.raises(ValueError):
        catalog.cost("kling-2.6", "480p", 5)


def test_unsupported_duration_raises(catalog: Catalog) -> None:
    with pytest.raises(ValueError):
        catalog.cost("kling-2.6", "720p", 7)


def test_unknown_model_raises(catalog: Catalog) -> None:
    with pytest.raises(UnknownModel):
        catalog.get("nope-9000")


def test_catalog_has_all_fifteen_models(catalog: Catalog) -> None:
    assert {spec.id for spec in catalog.models} == EXPECTED_IDS


def test_only_three_models_are_on_the_free_plan(catalog: Catalog) -> None:
    free = {spec.id for spec in catalog.models if spec.free_plan}
    assert free == {"ltx-2.5", "minimax-h3", "wan-2.2"}


def test_duration_ranges_and_lists(catalog: Catalog) -> None:
    assert catalog.get("ltx-2.5").durations == DurationRange(min=1, max=60)
    assert catalog.get("wan-2.2").durations == [3, 4, 5, 6, 7, 8, 9, 10, 15]
    assert catalog.get("kling-2.6").durations == [5, 10]


def test_wan_22_allows_15_but_not_11(catalog: Catalog) -> None:
    assert catalog.cost("wan-2.2", "480p", 15) == 360
    with pytest.raises(ValueError):
        catalog.cost("wan-2.2", "480p", 11)


def test_range_bounds_are_enforced(catalog: Catalog) -> None:
    with pytest.raises(ValueError):
        catalog.cost("ltx-2.5", "480p", 61)
    with pytest.raises(ValueError):
        catalog.cost("ltx-2.5", "480p", 0)


def test_kling_30_audio_extras_are_stored(catalog: Catalog) -> None:
    assert catalog.get("kling-3.0").audio_extra == {"720p": 24, "1080p": 36, "4k": 24}


def test_every_model_cost_is_rate_times_seconds(catalog: Catalog) -> None:
    for spec in catalog.models:
        for resolution, rate in spec.rates.items():
            seconds = (
                spec.durations.min
                if isinstance(spec.durations, DurationRange)
                else spec.durations[0]
            )
            assert catalog.cost(spec.id, resolution, seconds) == rate * seconds
