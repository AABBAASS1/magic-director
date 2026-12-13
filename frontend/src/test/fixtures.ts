// Shapes copied from a real demo-mode run (POST /api/runs with the cold-brew idea),
// so the tests exercise the same JSON the backend sends.
import type { RunOut, Tally } from "../api/types";

export const DRAFTS_CAUGHT_ESTIMATE_FORMULA =
  "drafts caught ≈ 0.50 × Σ(full − draft) − Σ draft, over drafted shots = 264 − 192 = 72";
export const DRAFTS_CAUGHT_ACTUAL_FORMULA =
  "drafts caught = Σ re-rolls × (full − draft) − Σ draft, over drafted shots = 0 − 192 = −192";
export const BASELINE_FORMULA = "baseline = Σ full-quality cost × (1 + 0.50) = 1,944";

export function makeTally(overrides: Partial<Tally> = {}): Tally {
  return {
    predicted: 1872,
    spent: 0,
    reserved: 0,
    remaining: 2500,
    baseline: 1944,
    baseline_formula: BASELINE_FORMULA,
    savings: [
      {
        source: "drafts_caught",
        credits: 72,
        basis: "estimate",
        formula: DRAFTS_CAUGHT_ESTIMATE_FORMULA,
        note: null,
      },
    ],
    saved: 72,
    basis: "estimate",
    reroll_rate: 0.5,
    reroll_source: "assumption",
    overrun: 0,
    ...overrides,
  };
}

export function makeRun(overrides: Partial<RunOut> = {}): RunOut {
  return {
    id: "run-1",
    status: "PLANNED",
    idea: "15-second ad for a cold-brew can",
    coming_soon_suggestion: null,
    budget: 2500,
    final_resolution: "1080p",
    forecast: null,
    tally: makeTally(),
    shots: [],
    pause: null,
    video_url: null,
    demo_mode: true,
    ...overrides,
  };
}
