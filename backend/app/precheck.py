"""`python -m app.precheck`: what the real video test will cost. Spends nothing.

Makes only free calls: Magic Hour's account balance and price estimates for the built-in
3-shot plan, and OpenRouter's key and model lookups. Run it before turning DEMO_MODE off.
"""

import sys
from typing import Any

import httpx

from app.catalog.catalog import Catalog
from app.config import Settings
from app.job_kind import ANCHOR_SHOT_ID, JobKind
from app.planning.fake import FakePlanner
from app.providers.base import JobSpec, ProviderRejected
from app.providers.magic_hour import MagicHourProvider


def report(provider: MagicHourProvider, catalog: Catalog, settings: Settings) -> list[str]:
    account = provider.account()
    allowed = catalog.restricted_to(settings.video_model_ids).models
    planner = FakePlanner(key_model=allowed[0].id, simple_model=allowed[-1].id)
    shots = planner.plan("test", planner.brief("test").brief, None).plan.shots
    resolution = settings.default_final_resolution
    image_model, size, _ = catalog.cheapest_image()
    still = provider.quote(JobSpec(shot_id=ANCHOR_SHOT_ID, kind=JobKind.ANCHOR, model=image_model,
                                   resolution=size, seconds=0, prompt=""))
    pictures = still * settings.look_takes
    lines = [f"Key works. Plan: {account.tier}. Balance: {account.credits:,} credits.",
             f"  Main shot ({image_model}, {size}): {settings.look_takes} × {still} = "
             f"{pictures} credits"]
    if settings.shot_previews:
        edit_model, edit_size, _ = catalog.cheapest_edit()
        each = provider.quote(JobSpec(shot_id="0", kind=JobKind.STILL, model=edit_model,
                                      resolution=edit_size, seconds=0, prompt=""))
        lines.append(f"  A picture per shot ({edit_model}, {edit_size}): {len(shots)} × {each} = "
                     f"{len(shots) * each} credits")
        pictures += len(shots) * each
    total = pictures
    for shot in shots:
        price = provider.quote(JobSpec(shot_id=str(shot.index), kind=JobKind.FINAL, model=shot.model,
                                       resolution=resolution, seconds=shot.seconds, prompt=""))
        total += price
        lines.append(f"  Shot {shot.index + 1} ({shot.model}, {resolution}, {shot.seconds} s): "
                     f"{price} credits")
    lines.append(f"One full video, no re-rolls: {total} credits. "
                 f"Hard cap per run: {settings.default_budget} credits.")
    if account.credits < total:
        lines.append(f"Your balance is not enough for that ({account.credits:,} credits).")
    if account.auto_reload != "disabled":
        lines.append(f"WARNING: Auto Reload is {account.auto_reload} on this account, so running low "
                     "can buy more credits with real money. Turn it off in Magic Hour first.")
    lines.append("Nothing was spent by this check.")
    return lines


OPENROUTER = "https://openrouter.ai/api/v1"


def planner_report(settings: Settings, http: httpx.Client) -> tuple[list[str], bool]:
    """Will the planner answer? The lines to print, and whether a run is worth starting."""
    if not settings.llm_enabled:
        return ["No OpenRouter key: every idea gets the built-in 3-shot plan, and drafts are "
                "not checked."], True
    headers = {"Authorization": f"Bearer {settings.openrouter_api_key.get_secret_value().strip()}"}
    try:
        reply = http.get(f"{OPENROUTER}/key", headers=headers, timeout=20)
        if reply.status_code == 401:
            return ["OpenRouter refused your key (HTTP 401). Make a new one at "
                    "openrouter.ai/settings/keys and put it in .env as OPENROUTER_API_KEY."], False
        key: dict[str, Any] = reply.raise_for_status().json()["data"]
        listed = http.get(f"{OPENROUTER}/models", timeout=20).raise_for_status().json()["data"]
        models: dict[str, dict[str, Any]] = {model["id"]: model for model in listed}
    except httpx.HTTPStatusError as error:
        return [f"OpenRouter answered HTTP {error.response.status_code}. Try again in a minute."], False
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        return [f"Couldn't check OpenRouter ({type(error).__name__}). Try again in a minute."], False

    problems: list[str] = []
    notes: list[str] = []
    left = key.get("limit_remaining")
    if left is not None and left <= 0:
        problems.append("Your OpenRouter key has reached its spending limit. Raise it at "
                        "openrouter.ai/settings/keys.")
    if key.get("is_free_tier"):
        notes.append("This OpenRouter account has never bought credits, so paid models may be "
                     "refused.")
    for name in ("planner_model", "small_job_model", "fallback_model", "vision_model",
                 "vision_fallback_model", "edit_model"):
        model_id = getattr(settings, name)
        model = models.get(model_id)
        if model is None:
            problems.append(f"OpenRouter no longer lists {model_id}. Change {name.upper()} in .env.")
            continue
        if name.startswith(("vision", "edit")) and "image" not in (
                model.get("architecture") or {}).get("input_modalities", []):
            problems.append(f"{model_id} can't read images. Change {name.upper()} in .env.")
        if "structured_outputs" not in (model.get("supported_parameters") or []):
            notes.append(f"{model_id} ({name.upper()}) may not keep to the plan's format.")
    if problems:
        return problems + notes, False
    return [f"OpenRouter key works. Planner: {settings.planner_model}.", *notes], True


def main() -> int:
    settings = Settings()
    if not settings.magic_hour_key:
        print("MAGIC_HOUR_API_KEY is empty in .env. Add your key there and run this again.")
        return 1
    with httpx.Client() as http:
        try:
            lines = report(MagicHourProvider(settings.magic_hour_key, http), Catalog.load(), settings)
        except ProviderRejected as error:
            print(f"{error}. Nothing was spent.")
            return 1
        planner_lines, planner_ok = planner_report(settings, http)
    print("\n".join([*planner_lines, "", *lines]))
    return 0 if planner_ok else 1


if __name__ == "__main__":
    sys.exit(main())
