import { formatCredits } from "../lib/format";

/**
 * Pure numbers and words behind the charts (ForecastRing, SavingsBars, ShotCostBars), so
 * what a chart draws and what its text alternative reads are worked out in one place.
 * Every input is a backend figure; these only turn them into shares and sentences.
 */

/** The forecast as a whole-number percent of the budget (101+ when over). */
export function budgetPercent(forecast: number, budget: number): number {
  if (budget <= 0) return forecast > 0 ? 100 : 0;
  return Math.round((forecast / budget) * 100);
}

/** What the ring draws: the forecast before anything is spent, the real spend after. */
export type RingLabel = "forecast" | "spent";

export interface RingFigure {
  value: number;
  label: RingLabel;
}

/**
 * Before any credit is spent the ring shows the forecast; once anything is spent, or the
 * run is closed (its forecast is history), it shows what was spent. Both are backend figures.
 */
export function ringFigure(tally: { predicted: number; spent: number; closed: boolean }): RingFigure {
  if (tally.spent > 0 || tally.closed) return { value: tally.spent, label: "spent" };
  return { value: tally.predicted, label: "forecast" };
}

export type RingVerdict = "Finished" | "Over budget" | "Needs more budget" | "Within budget";

/**
 * The pill beside the ring. The ring may show what was spent, which can fit while the
 * plan's full forecast does not (a run paused at the cap): that is "Needs more budget",
 * never "Within budget".
 */
export function ringVerdict({
  value,
  budget,
  closed,
  forecast = value,
}: {
  value: number;
  budget: number;
  closed: boolean;
  /** The run's whole predicted cost; defaults to the ring's own figure. */
  forecast?: number;
}): RingVerdict {
  if (closed) return "Finished";
  if (value > budget) return "Over budget";
  return forecast > budget ? "Needs more budget" : "Within budget";
}

export function ringDescription(value: number, budget: number, label: RingLabel = "forecast"): string {
  const percent = budgetPercent(value, budget);
  const verdict = value > budget ? "over the budget" : "within the budget";
  const name = label === "spent" ? "Spent" : "Forecast";
  return `${name} ${formatCredits(value)} credits, ${percent}% of the ${formatCredits(budget)} budget, ${verdict}`;
}

/** The two bars of the savings chart, as shares of the longer one. */
export interface SavingsShares {
  baseline: number;
  spent: number;
}

export function savingsShares(baseline: number, spent: number): SavingsShares {
  const longest = Math.max(baseline, spent, 1);
  return { baseline: baseline / longest, spent: spent / longest };
}

export function savingsDescription(baseline: number, spent: number, saved: number): string {
  const head = `Without drafts ${formatCredits(baseline)} credits, spent ${formatCredits(spent)}`;
  if (saved > 0) return `${head}, ${formatCredits(saved)} saved`;
  if (saved === 0) return `${head}, broke even`;
  return `${head}, ${formatCredits(-saved)} more than without drafts`;
}

/** One shot's draft and full-quality cost as shares of the most expensive shot's pair. */
export interface ShotCost {
  index: number;
  draft: number;
  final: number;
}

export function shotCostScale(shots: ShotCost[]): number {
  return Math.max(1, ...shots.map((shot) => shot.draft + shot.final));
}

export function shotCostDescription(shots: ShotCost[]): string {
  const parts = shots.map((shot) =>
    shot.draft > 0
      ? `shot ${shot.index + 1}: draft ${formatCredits(shot.draft)}, full quality ${formatCredits(shot.final)}`
      : `shot ${shot.index + 1}: no draft, full quality ${formatCredits(shot.final)}`,
  );
  return `Cost per shot: ${parts.join("; ")}`;
}
