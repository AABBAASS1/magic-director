import type { Forecast, RunOut } from "../api/types";
import { formatCredits } from "./format";

/** The credits for one generated anchor when the forecast does not say (Magic Hour docs: 5). */
export const DEFAULT_ANCHOR_CREDITS = 5;

/**
 * The first frame is still being made: approved, status DRAFTING, no image yet. An
 * uploaded photo has its URL from the start and old runs have no anchor price, so
 * neither counts.
 */
export function makingFirstFrame(run: Pick<RunOut, "status" | "anchor_url" | "forecast">): boolean {
  return run.status === "DRAFTING" && !run.anchor_url && (run.forecast?.anchor ?? 0) > 0;
}

/** What "Make a new one" costs. */
export function anchorCredits(forecast: Forecast | null): number {
  return forecast?.anchor || DEFAULT_ANCHOR_CREDITS;
}

/**
 * What accepting the anchor buys next: one draft for each drafted shot, one full-quality
 * render for each shot that skips the draft. A display-only sum of the backend's prices.
 */
export function firstRenderCost(forecast: Forecast): number {
  return forecast.shots.reduce((sum, shot) => sum + (shot.policy === "draft" ? shot.draft : shot.final), 0);
}

/** "1 draft, 2 full-quality renders", counted from the forecast's per-shot policy. */
export function firstRenderWords(forecast: Forecast): string {
  const drafted = forecast.shots.filter((shot) => shot.policy === "draft").length;
  const direct = forecast.shots.length - drafted;
  const parts: string[] = [];
  if (drafted > 0) parts.push(drafted === 1 ? "1 draft" : `${drafted} drafts`);
  if (direct > 0) parts.push(direct === 1 ? "1 full-quality render" : `${direct} full-quality renders`);
  return parts.join(", ");
}

export function firstRenderSentence(forecast: Forecast): string {
  return `${firstRenderWords(forecast)} for ${formatCredits(firstRenderCost(forecast))} credits`;
}
