import type { Tally } from "../api/types";
import { formatCredits } from "../lib/format";

/**
 * How the budget meter splits the budget. Pure arithmetic, kept apart from the JSX so
 * the numbers the strip draws and the numbers its text alternative reads are the same.
 *
 * Every part under the cap is clamped in draw order (spent, reserved, forecast,
 * headroom): each gets min(its value, what the earlier parts left of the budget). So the
 * drawn parts always add up to the budget, and whatever did not fit is counted once, in
 * overCap, and drawn in red past the cap edge.
 */
export interface MeterSegments {
  /** Spent credits drawn under the cap. */
  spent: number;
  /** Reserved credits drawn under the cap. */
  reserved: number;
  /** Forecast not yet spent or reserved, drawn under the cap. */
  forecastLeft: number;
  /** Budget nobody has claimed yet, not even the forecast. */
  headroom: number;
  /** Everything (forecast or real spend) that runs past the cap. 0 when it all fits. */
  overCap: number;
}

/**
 * The only tally figures the meter draws. The Idea screen passes zeros (no run yet).
 * forecast_left comes from the backend: it is 0 once a run is closed, because what a
 * finished run did not spend never will be. closed only changes the words.
 */
export type MeterFigures = Pick<Tally, "spent" | "reserved" | "forecast_left"> &
  Partial<Pick<Tally, "closed">>;

export function meterSegments(tally: MeterFigures, budget: number): MeterSegments {
  const forecastTotal = Math.max(0, tally.forecast_left);
  const claimed = tally.spent + tally.reserved + forecastTotal;

  let room = Math.max(0, budget);
  const fit = (credits: number): number => {
    const drawn = Math.min(credits, room);
    room -= drawn;
    return drawn;
  };
  const spent = fit(tally.spent);
  const reserved = fit(tally.reserved);
  const forecastLeft = fit(forecastTotal);
  const headroom = room;

  return {
    spent,
    reserved,
    forecastLeft,
    headroom,
    overCap: claimed - (spent + reserved + forecastLeft),
  };
}

/**
 * spentPastCap: true when real spend itself passed the budget, so the drawn "spent"
 * part is only the share under the cap and must not be read as the whole spend.
 */
export function meterDescription(
  segments: MeterSegments,
  budget: number,
  spentPastCap = false,
  closed = false,
): string {
  if (closed) {
    // A finished run has no forecast left: what is not spent is simply left over.
    const parts = [
      `${formatCredits(segments.spent)} spent`,
      `${formatCredits(segments.reserved)} reserved`,
      `${formatCredits(segments.headroom)} left in budget`,
      `cap ${formatCredits(budget)}`,
    ];
    if (segments.overCap > 0) parts.push(`${formatCredits(segments.overCap)} over the cap`);
    return `Budget meter: ${parts.join(", ")}`;
  }
  const parts = [
    spentPastCap
      ? `${formatCredits(segments.spent)} spent under the cap`
      : `${formatCredits(segments.spent)} spent`,
    `${formatCredits(segments.reserved)} reserved`,
    segments.overCap > 0
      ? `${formatCredits(segments.forecastLeft)} forecast under the cap`
      : `${formatCredits(segments.forecastLeft)} forecast still to spend`,
    `${formatCredits(segments.headroom)} headroom after forecast`,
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
