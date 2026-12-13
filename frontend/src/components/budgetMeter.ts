import type { Tally } from "../api/types";
import { formatCredits } from "../lib/format";

/**
 * How the budget meter splits the budget. Pure arithmetic, kept apart from the JSX so
 * the numbers the strip draws and the numbers its text alternative reads are the same.
 */
export interface MeterSegments {
  spent: number;
  reserved: number;
  /** Forecast credits not yet spent or reserved: max(0, predicted − spent − reserved). */
  forecastLeft: number;
  /** Budget nobody has claimed yet, not even the forecast. */
  headroom: number;
  /** How far the forecast (or real spend) runs past the cap. 0 when it fits. */
  overCap: number;
}

export function meterSegments(tally: Tally, budget: number): MeterSegments {
  const committed = tally.spent + tally.reserved;
  const forecastLeft = Math.max(0, tally.predicted - committed);
  const claimed = committed + forecastLeft;
  return {
    spent: tally.spent,
    reserved: tally.reserved,
    forecastLeft,
    headroom: Math.max(0, budget - claimed),
    overCap: Math.max(0, claimed - budget),
  };
}

export function meterDescription(segments: MeterSegments, budget: number): string {
  const parts = [
    `${formatCredits(segments.spent)} spent`,
    `${formatCredits(segments.reserved)} reserved`,
    `${formatCredits(segments.forecastLeft)} forecast still to spend`,
    `${formatCredits(segments.headroom)} headroom`,
    `cap ${formatCredits(budget)}`,
  ];
  if (segments.overCap > 0) parts.push(`${formatCredits(segments.overCap)} over the cap`);
  return `Budget meter: ${parts.join(", ")}`;
}

/** A share of the budget as a CSS percentage, never wider than the whole strip. */
export function shareOfBudget(credits: number, budget: number): string {
  if (budget <= 0) return "0%";
  return `${Math.min(100, (credits / budget) * 100)}%`;
}
