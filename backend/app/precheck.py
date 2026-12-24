"""`python -m app.precheck`: what the real video test will cost. Spends nothing.

Makes only free calls (account balance and price estimates) with the key in .env, for the
built-in 3-shot plan. Run it before turning DEMO_MODE off.
"""

import sys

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
    lines = [f"Key works. Plan: {account.tier}. Balance: {account.credits:,} credits.",
             f"  First frame ({image_model}, {size}): {still} credits"]
    total = still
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
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
