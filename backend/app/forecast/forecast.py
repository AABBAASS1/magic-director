"""Credit forecast: what a run will cost, what plain full-quality re-rolling would cost,
and the itemized difference. Every figure is integer maths a person can redo by hand."""

import math
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel, computed_field
from sqlmodel import Session, col, func, select

from app.catalog.catalog import Catalog
from app.forecast.draft_policy import decide_draft
from app.planning.schema import Shot
from app.runs.models import Run, RunStatus, ShotRow


def ceil_times(rate: float, credits: int) -> int:
    """ceil(rate x credits) without float noise.

    In floats 0.1 * 30 is 3.0000000000000004, which would round up to 4. Fraction(str(rate))
    uses the decimal as written (0.1), so the product is exact and ceil is exact.
    """
    exact = Fraction(str(rate)) * credits
    return math.ceil(exact)


class SavingsLine(BaseModel):
    source: Literal["drafts_caught", "prompt_check", "model_choice", "dropped_shots"]
    credits: int
    basis: Literal["estimate", "actual"]
    formula: str
    note: str | None = None


def drafts_caught(
    drafted: list[tuple[int, int, int]],
    direct_full: list[int],
    reroll_rate: float | None,
) -> SavingsLine:
    """Credits saved because re-rolls hit cheap drafts instead of full-quality renders.

    drafted: (draft_cost, full_cost, attempts) per drafted shot.
    direct_full: full cost of each shot that skipped the draft.
    reroll_rate: given -> estimate before the run; None -> actual from real attempts.
    Never clamped: an actual line is negative when a draft was approved first time.
    """
    draft_sum = sum(d for d, _, _ in drafted)
    full_sum = sum(f for _, f, _ in drafted)
    direct_sum = sum(direct_full)
    # draft_sum is also subtracted below: drafts are paid for whether or not they catch anything
    if reroll_rate is not None:
        # Rounded exactly like the forecast's re-rolls and baseline so lines sum to baseline - total.
        without_drafts = ceil_times(reroll_rate, full_sum + direct_sum)
        as_planned = ceil_times(reroll_rate, draft_sum + direct_sum)
        net = without_drafts - as_planned - draft_sum
        rate = f"{reroll_rate:.2f}"
        return SavingsLine(
            source="drafts_caught",
            credits=net,
            basis="estimate",
            # Both round-ups spelled out with their numbers, so anyone can redo it by hand.
            formula=(
                "drafts caught (estimate) = re-rolls if no shot drafted − re-rolls as planned "
                f"− drafts = ceil({rate} × {full_sum + direct_sum:,}) − "
                f"ceil({rate} × {draft_sum + direct_sum:,}) − {draft_sum:,} "
                f"= {without_drafts:,} − {as_planned:,} − {draft_sum:,} = {net:,}"
            ),
        )
    gross = sum((attempts - 1) * (f - d) for d, f, attempts in drafted)
    net = gross - draft_sum
    return SavingsLine(
        source="drafts_caught",
        credits=net,
        basis="actual",
        formula=(
            f"drafts caught = sum of (re-rolls × (full − draft)) − sum of draft, "
            f"over drafted shots = {gross:,} − {draft_sum:,} = {net:,}"
        ),
    )


class ShotForecast(BaseModel):
    index: int
    draft: int  # 0 for a direct shot
    final: int
    policy: Literal["draft", "direct"]
    reason: str


class Forecast(BaseModel):
    # The anchor image, made once before the drafts; 0 for an uploaded photo and for
    # forecasts saved before the anchor existed.
    anchor: int = 0
    # How many photos `anchor` buys to choose from; 1 on forecasts saved before there were
    # several. The run follows its forecast, so it only ever does what was priced.
    takes: int = 1
    # One picture per shot before any video; 0 when they are off, and on older forecasts.
    stills: int = 0
    drafts: int
    rerolls: int
    finals: int
    total: int
    baseline: int
    savings: list[SavingsLine]
    saved: int
    reroll_rate: float
    reroll_source: str
    final_resolution: str
    shots: list[ShotForecast]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def finalize_cost(self) -> int:
        """What "Render full quality" costs: the full price of every drafted shot.

        A shot that skipped its draft was already rendered at full quality, and that
        render is reused, so it adds nothing here. Computed rather than stored, so
        forecasts saved before this field existed still report it.
        """
        return sum(shot.final for shot in self.shots if shot.policy == "draft")

    # The formulas below are computed from the stored figures, like finalize_cost, so a
    # forecast saved before they existed still shows them. The UI prints them verbatim.

    @computed_field  # type: ignore[prop-decorator]
    @property
    def anchor_formula(self) -> str:
        if self.anchor == 0:
            return "anchor image = your own photo, no credits = 0"
        if self.takes > 1:
            return f"first photos = {self.takes} × {self.anchor // self.takes:,} = {self.anchor:,}"
        return f"anchor image = one still of the subject, made once = {self.anchor:,}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def stills_formula(self) -> str:
        count = len(self.shots)
        each = self.stills // count if count else 0
        return f"shot pictures = {count} shots × {each:,} = {self.stills:,}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def drafts_formula(self) -> str:
        drafted = [shot.draft for shot in self.shots if shot.policy == "draft"]
        return f"drafts = sum of draft prices over drafted shots = {_spell_sum(drafted)}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def rerolls_formula(self) -> str:
        """Same sum as forecast(): drafts, plus the full price of every skipped-draft shot."""
        direct = sum(shot.final for shot in self.shots if shot.policy == "direct")
        rate = f"{self.reroll_rate:.2f}"
        return (
            f"re-rolls = {rate} × (sum of drafts over drafted shots + sum of full quality "
            f"over skipped-draft shots), rounded up = {rate} × ({self.drafts:,} + {direct:,}) "
            f"= {self.rerolls:,}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def finals_formula(self) -> str:
        fulls = [shot.final for shot in self.shots]
        return f"full quality = sum of full-quality prices over all shots = {_spell_sum(fulls)}"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_formula(self) -> str:
        if self.takes > 1 or self.stills:
            return (
                f"total = first photos + shot pictures + drafts + re-rolls + full quality = "
                f"{self.anchor:,} + {self.stills:,} + {self.drafts:,} + {self.rerolls:,} + "
                f"{self.finals:,} = {self.total:,}"
            )
        return (
            f"total = anchor image + drafts + re-rolls + full quality = {self.anchor:,} + "
            f"{self.drafts:,} + {self.rerolls:,} + {self.finals:,} = {self.total:,}"
        )


def _spell_sum(values: list[int]) -> str:
    """One term as itself (192); several spelled out (288 + 720 + 288 = 1,296); none as 0."""
    if len(values) <= 1:
        return f"{sum(values):,}"
    return " + ".join(f"{value:,}" for value in values) + f" = {sum(values):,}"


def forecast(
    shots: list[Shot],
    catalog: Catalog,
    final_resolution: str,
    reroll_rate: float,
    reroll_source: str,
    anchor: int = 0,
    takes: int = 1,
    still: int = 0,
) -> Forecast:
    """Price a plan. `anchor` is one anchor image's credits (0 for an uploaded photo), bought
    `takes` times; `still` is one shot picture's. Both go into the total and the baseline
    alike, since they are bought whether or not the clips are drafted first.
    Raises ValueError if a shot's model, resolution or length is unsupported."""
    shot_forecasts: list[ShotForecast] = []
    drafted: list[tuple[int, int, int]] = []
    direct_full: list[int] = []
    for shot in shots:
        draft_cost = catalog.cost(
            shot.model, catalog.lowest_resolution(shot.model), shot.seconds
        )
        full_cost = catalog.cost(shot.model, final_resolution, shot.seconds)
        decision = decide_draft(draft_cost, full_cost, reroll_rate)
        if decision.policy == "draft":
            # attempts=1 is a placeholder: the estimate branch of drafts_caught ignores it.
            drafted.append((draft_cost, full_cost, 1))
        else:
            direct_full.append(full_cost)
        shot_forecasts.append(
            ShotForecast(
                index=shot.index,
                draft=draft_cost if decision.policy == "draft" else 0,
                final=full_cost,
                policy=decision.policy,
                reason=decision.reason,
            )
        )

    drafts = sum(d for d, _, _ in drafted)
    finals = sum(s.final for s in shot_forecasts)
    # A skipped shot re-rolls at full price, so its full cost joins the re-roll base.
    rerolls = ceil_times(reroll_rate, drafts + sum(direct_full))
    looks = anchor * takes
    stills = still * len(shots)
    total = looks + stills + drafts + rerolls + finals
    baseline = looks + stills + finals + ceil_times(reroll_rate, finals)
    savings = [drafts_caught(drafted, direct_full, reroll_rate)]
    return Forecast(
        anchor=looks,
        takes=takes,
        stills=stills,
        drafts=drafts,
        rerolls=rerolls,
        finals=finals,
        total=total,
        baseline=baseline,
        savings=savings,
        saved=sum(line.credits for line in savings),
        reroll_rate=reroll_rate,
        reroll_source=reroll_source,
        final_resolution=final_resolution,
        shots=shot_forecasts,
    )


def reroll_rate_source(session: Session, assumed: float, min_runs: int) -> tuple[float, str]:
    """The re-roll rate to forecast with, and where it came from.

    Until `min_runs` runs have finished we only have an assumption. After that we use what
    really happened: extra review renders (draft_attempts - 1) per shot, over finished runs.
    """
    finished_ids = select(Run.id).where(Run.status == RunStatus.FINAL_READY)
    run_count = len(session.exec(finished_ids).all())
    if run_count < min_runs:
        return assumed, "assumption"
    shot_count, attempts = session.exec(
        select(func.count(col(ShotRow.id)), func.coalesce(func.sum(ShotRow.draft_attempts), 0)).where(
            col(ShotRow.run_id).in_(finished_ids)
        )
    ).one()
    if shot_count == 0:
        return assumed, "assumption"  # nothing to divide by
    # Rounded to the 2 decimals the screen shows, so every forecast figure computed from
    # it can be redone by hand from the rate on screen (3/11 is shown and used as 0.27).
    observed = round((attempts - shot_count) / shot_count, 2)
    return observed, f"observed ({run_count} runs)"
