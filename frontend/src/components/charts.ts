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

export function ringDescription(forecast: number, budget: number): string {
  const percent = budgetPercent(forecast, budget);
  const verdict = forecast > budget ? "over the budget" : "within the budget";
  return `Forecast ${formatCredits(forecast)} credits, ${percent}% of the ${formatCredits(budget)} budget, ${verdict}`;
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
