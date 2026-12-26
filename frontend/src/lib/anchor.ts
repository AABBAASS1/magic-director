import type { Forecast, RunOut } from "../api/types";

/**
 * The first frame is still being made: approved, status DRAFTING, no image yet. An
 * uploaded photo has its URL from the start and old runs have no anchor price, so
 * neither counts.
 */
export function makingFirstFrame(run: Pick<RunOut, "status" | "anchor_url" | "forecast">): boolean {
  return run.status === "DRAFTING" && !run.anchor_url && (run.forecast?.anchor ?? 0) > 0;
}

/**
 * What accepting the anchor buys next: one draft for each drafted shot, one full-quality
 * render for each shot that skips the draft. A display-only sum of the backend's prices.
 */
export function firstRenderCost(forecast: Forecast): number {
  return forecast.shots.reduce((sum, shot) => sum + (shot.policy === "draft" ? shot.draft : shot.final), 0);
}

/** What picking the look buys next: the shot pictures, or the clips when the plan has none. */
export function afterLookCost(forecast: Forecast): number {
  return forecast.stills || firstRenderCost(forecast);
}
