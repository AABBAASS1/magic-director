// Shapes copied from a real demo-mode run (POST /api/runs with the cold-brew idea),
// so the tests exercise the same JSON the backend sends.
import type { Forecast, RunOut, ShotOut, Tally } from "../api/types";

export const DRAFTS_CAUGHT_ESTIMATE_FORMULA =
  "drafts caught ≈ 0.50 × Σ(full − draft) − Σ draft, over drafted shots = 264 − 192 = 72";
export const DRAFTS_CAUGHT_ACTUAL_FORMULA =
  "drafts caught = Σ re-rolls × (full − draft) − Σ draft, over drafted shots = 0 − 192 = −192";
export const BASELINE_FORMULA = "baseline = Σ full-quality cost × (1 + 0.50) = 1,944";

export function makeTally(overrides: Partial<Tally> = {}): Tally {
  const tally: Tally = {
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
    forecast_left: 0,
    closed: false,
    baseline_actual: null,
    baseline_actual_formula: null,
    ...overrides,
  };
  // Like the backend: the forecast not yet spent or reserved, none once the run is closed.
  if (overrides.forecast_left === undefined) {
    tally.forecast_left = tally.closed
      ? 0
      : Math.max(0, tally.predicted - tally.spent - tally.reserved);
  }
  return tally;
}

export const SKIP_DRAFT_REASON =
  "Skip draft: full quality (288) costs at most 3× the draft (96), so a draft can't pay off";
export const DRAFT_FIRST_REASON =
  "Draft first: full quality (720) costs more than 3× the draft (192)";

/** The demo plan's forecast at 1080p: 3 shots, only shot 1 drafts. */
export function makeForecast(overrides: Partial<Forecast> = {}): Forecast {
  return {
    drafts: 192,
    rerolls: 384,
    finals: 1296,
    total: 1872,
    baseline: 1944,
    savings: makeTally().savings,
    saved: 72,
    reroll_rate: 0.5,
    reroll_source: "assumption",
    final_resolution: "1080p",
    finalize_cost: 720,
    shots: [
      { index: 0, draft: 0, final: 288, policy: "direct", reason: SKIP_DRAFT_REASON },
      { index: 1, draft: 192, final: 720, policy: "draft", reason: DRAFT_FIRST_REASON },
      { index: 2, draft: 0, final: 288, policy: "direct", reason: SKIP_DRAFT_REASON },
    ],
    ...overrides,
  };
}

const IDEA = "15-second ad for a cold-brew can";

function makeShot(index: number, overrides: Partial<ShotOut>): ShotOut {
  return {
    id: `shot-${index}`,
    index,
    description: "",
    prompt: "",
    model: "ltx-2.5",
    model_reason: "",
    seconds: 4,
    status: "PENDING",
    policy: "direct",
    policy_reason: SKIP_DRAFT_REASON,
    draft_attempts: 0,
    draft_url: null,
    final_url: null,
    spent: 0,
    ...overrides,
  };
}

/** The demo plan's three shots, as the backend returns them for a PLANNED run. */
export function makeShots(): ShotOut[] {
  return [
    makeShot(0, {
      description: "Hook: a close-up that stops the scroll",
      prompt: `Attention-grabbing opening shot for: ${IDEA}`,
      model_reason: "Cheap model is enough for a simple hook",
    }),
    makeShot(1, {
      description: `Product moment: ${IDEA}`,
      prompt: `The main subject in action, detailed and realistic, for: ${IDEA}`,
      model: "wan-3.0",
      model_reason: "The key shot gets the stronger model",
      policy: "draft",
      policy_reason: DRAFT_FIRST_REASON,
    }),
    makeShot(2, {
      description: "Payoff: the result, then a call to action",
      prompt: `Closing shot with a clear call to action for: ${IDEA}`,
      model_reason: "Cheap model is enough for a simple closing shot",
    }),
  ];
}

export function makeRun(overrides: Partial<RunOut> = {}): RunOut {
  return {
    id: "run-1",
    status: "PLANNED",
    idea: IDEA,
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
