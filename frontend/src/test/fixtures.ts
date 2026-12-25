// Shapes copied from a real demo-mode run (POST /api/runs with the cold-brew idea),
// so the tests exercise the same JSON the backend sends.
import type { Brief, BriefVerdictOut, Forecast, PromptChangeOut, RunOut, ShotOut, Tally } from "../api/types";

export const DRAFTS_CAUGHT_ESTIMATE_FORMULA =
  "drafts caught (estimate) = re-rolls if no shot drafted − re-rolls as planned − drafts = ceil(0.50 × 1,296) − ceil(0.50 × 768) − 192 = 648 − 384 − 192 = 72";
export const DRAFTS_CAUGHT_ACTUAL_FORMULA =
  "drafts caught = sum of (re-rolls × (full − draft)) − sum of draft, over drafted shots = 0 − 192 = −192";
export const BASELINE_FORMULA = "baseline = sum of full-quality cost × (1 + 0.50) = 1,944";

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
  "Full quality (288) costs at most 3× the draft (96), so a draft can't pay off";
export const DRAFT_FIRST_REASON =
  "Full quality (720) costs more than 3× the draft (192)";

export const DRAFTS_FORMULA = "drafts = sum of draft prices over drafted shots = 192";
export const REROLLS_FORMULA =
  "re-rolls = 0.50 × (sum of drafts over drafted shots + sum of full quality over skipped-draft shots), rounded up = 0.50 × (192 + 576) = 384";
export const FINALS_FORMULA =
  "full quality = sum of full-quality prices over all shots = 288 + 720 + 288 = 1,296";
export const TOTAL_FORMULA = "total = drafts + re-rolls + full quality = 192 + 384 + 1,296 = 1,872";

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
    drafts_formula: DRAFTS_FORMULA,
    rerolls_formula: REROLLS_FORMULA,
    finals_formula: FINALS_FORMULA,
    total_formula: TOTAL_FORMULA,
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
    remakes: 0,
    draft_url: null,
    still_url: null,
    final_url: null,
    starts_at: null,
    spent: 0,
    spent_formula: "0",
    covers: [],
    check: null,
    proposal: null,
    history: [],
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
    brief: null,
    failure_reason: null,
    budget: 2500,
    final_resolution: "1080p",
    forecast: null,
    tally: makeTally(),
    anchor_url: null,
    anchor_source: "generated",
    anchor_can_regenerate: false,
    takes: [],
    take_price: 5,
    still_price: 5,
    progress: null,
    shots: [],
    pause: null,
    video_url: null,
    cuts: [],
    edit: null,
    demo_mode: true,
    ...overrides,
  };
}

/** A brief as the planner makes it: two must-show items and one thing to avoid. */
export function makeBrief(overrides: Partial<Brief> = {}): Brief {
  return {
    subject: "A lighthouse keeper who finds a glowing seed",
    product: null,
    setting: "A storm-lit island at dusk",
    style: "Warm, cinematic, handheld",
    hook: "The seed starts to glow in her palm",
    must_show: [
      { id: "m1", text: "The glowing seed" },
      { id: "m2", text: "The lighthouse at night" },
    ],
    avoid: [{ id: "a1", text: "Any text on screen" }],
    ...overrides,
  };
}

/** A flagged check: m1 seen, m2 missing, as the demo's fake checker makes it. */
export function makeCheck(overrides: Partial<BriefVerdictOut> = {}): BriefVerdictOut {
  return {
    flagged: true,
    label: "The lighthouse at night missing",
    score: 0.5,
    items: [
      { id: "m1", state: "seen", note: "The seed glows in her palm" },
      { id: "m2", state: "missing", note: "No lighthouse in frame" },
    ],
    avoid_seen: [],
    ...overrides,
  };
}

/** A rewrite waiting for the user's confirm. */
export function makeProposal(overrides: Partial<PromptChangeOut> = {}): PromptChangeOut {
  return {
    id: "change-1",
    shot_id: "shot-1",
    created_at: "2026-12-14T10:00:00Z",
    feedback: "Make the lighthouse bigger",
    old_prompt: "The main subject in action, detailed and realistic",
    new_prompt: "The lighthouse fills the frame at night, the main subject in action",
    reason: "The lighthouse was missing, so the prompt now names it first.",
    quote: 192,
    status: "proposed",
    source: "user",
    ...overrides,
  };
}
