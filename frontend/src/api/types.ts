// Mirrors the backend's JSON exactly (backend/app/api/schemas.py, runs/tally.py,
// forecast/forecast.py). Field names stay snake_case so a response needs no mapping.

export type RunStatus =
  | "COMING_SOON"
  | "PLANNED"
  | "DRAFTING"
  | "ANCHOR_READY"
  | "PREVIEWS_READY"
  | "DRAFTS_READY"
  | "FINALIZING"
  | "FINAL_READY"
  | "PAUSED_BUDGET"
  | "FAILED";

export type ShotStatus =
  | "PENDING"
  | "DRAFTING"
  | "DRAFT_READY"
  | "APPROVED"
  | "REJECTED"
  | "FINALIZING"
  | "FINAL_READY"
  | "FAILED";

export type Basis = "estimate" | "actual";
export type DraftPolicy = "draft" | "direct";
export type FinalResolution = "480p" | "720p" | "1080p";
export type SavingsSource = "drafts_caught" | "prompt_check" | "model_choice" | "dropped_shots";

export interface SavingsLine {
  source: SavingsSource;
  credits: number;
  basis: Basis;
  formula: string;
  note: string | null;
}

export interface ShotForecast {
  index: number;
  /** 0 for a shot that skips the draft. */
  draft: number;
  final: number;
  policy: DraftPolicy;
  reason: string;
}

export interface Forecast {
  /** The photos of the main shot, together (15 for three, 0 for the user's own photo). Absent on old runs. */
  anchor?: number;
  /** How many photos `anchor` buys to pick from. Absent on old runs. */
  takes?: number;
  /** One picture per shot, together; 0 or absent when the plan has none. */
  stills?: number;
  anchor_formula?: string;
  stills_formula?: string;
  drafts: number;
  rerolls: number;
  finals: number;
  total: number;
  baseline: number;
  savings: SavingsLine[];
  saved: number;
  reroll_rate: number;
  reroll_source: string;
  final_resolution: string;
  shots: ShotForecast[];
  /** What "Render full quality" costs: the full price of every drafted shot. */
  finalize_cost: number;
  /** Each figure's formula with its numbers filled in, shown verbatim. */
  drafts_formula: string;
  rerolls_formula: string;
  finals_formula: string;
  total_formula: string;
}

export interface Tally {
  predicted: number;
  spent: number;
  reserved: number;
  remaining: number;
  baseline: number;
  baseline_formula: string;
  savings: SavingsLine[];
  saved: number;
  basis: Basis;
  reroll_rate: number;
  /** "assumption" or "observed (N runs)". */
  reroll_source: string;
  overrun: number;
  /** Forecast credits not yet spent or reserved; 0 once the run is closed. */
  forecast_left: number;
  /** FINAL_READY or FAILED: nothing more will be spent; the forecast is history. */
  closed: boolean;
  /** After the run only: the same outcome priced without drafts. */
  baseline_actual: number | null;
  baseline_actual_formula: string | null;
}

export interface MustShow {
  id: "m1" | "m2" | "m3" | "m4" | "m5";
  text: string;
}

export interface AvoidItem {
  id: "a1" | "a2" | "a3" | "a4" | "a5";
  text: string;
}

/** The editable brief: 1 to 5 must_show items, 0 to 5 avoid items (backend planning/schema.py). */
export interface Brief {
  subject: string;
  product: string | null;
  setting: string;
  style: string;
  hook: string;
  must_show: MustShow[];
  avoid: AvoidItem[];
}

export type AnchorSource = "generated" | "uploaded";

export interface ItemVerdictOut {
  id: string;
  state: "seen" | "missing" | "unclear";
  note: string;
}

/** The on-brief check of a shot's latest draft. A flag only proposes; it never blocks. */
export interface BriefVerdictOut {
  flagged: boolean;
  /** "On brief", "Logo missing" or "Not checked". */
  label: string;
  score: number | null;
  items: ItemVerdictOut[];
  avoid_seen: ItemVerdictOut[];
  /** Something that could not exist as shown, like a can with a screw cap; null when it looks real. */
  broken?: string | null;
}

/** One rewrite of a shot's prompt: proposed, then applied or cancelled. */
export interface PromptChangeOut {
  id: string;
  shot_id: string;
  created_at: string;
  feedback: string;
  old_prompt: string;
  new_prompt: string;
  reason: string;
  /** Credits the re-roll costs if the user confirms; the confirm must send this number. */
  quote: number;
  status: "proposed" | "applied" | "cancelled";
  /** "check" is a fix proposed after an on-brief flag; it never spends without a confirm. */
  source: "user" | "check";
}

export interface ShotOut {
  id: string;
  index: number;
  description: string;
  prompt: string;
  model: string;
  model_reason: string;
  seconds: number;
  status: ShotStatus;
  /** "draft" or "direct" (plain str on the backend). */
  policy: string;
  policy_reason: string;
  draft_attempts: number;
  /** Times this shot was bought again after the video was finished. */
  remakes: number;
  draft_url: string | null;
  /** The picture this shot's clip starts from, once it is made. */
  still_url: string | null;
  final_url: string | null;
  /** Seconds into the finished video where this shot begins; null until it is finished. */
  starts_at: number | null;
  /** Deleted from the version on screen. */
  removed?: boolean;
  /** Credits really charged for this shot: drafts, re-rolls and its final. */
  spent: number;
  /** The same charges as count × unit price: "2 × 192 + 1 × 720 = 1,104". */
  spent_formula: string;
  /** Brief must_show ids this shot covers. */
  covers: string[];
  /** null until a draft has been checked, and on runs made before Phase 2. */
  check: BriefVerdictOut | null;
  /** The rewrite waiting for the user's confirm, if any. */
  proposal: PromptChangeOut | null;
  /** Applied and cancelled rewrites, newest first. */
  history: PromptChangeOut[];
}

export interface PauseOut {
  /** null when the pause is a frozen ledger rather than a shortfall. */
  needed: number | null;
  reason: string;
  /** The step the pause interrupted. */
  stage: "drafts" | "full_quality";
  /** Credits still needed to finish the plan from now (null when frozen). */
  to_finish: number | null;
  /** The budget that covers only the next render; it may pause again. */
  cover_next_budget: number | null;
  /** The budget that covers the rest of the plan as forecast. */
  cover_rest_budget: number | null;
}

/** One photo of the main shot the user can pick. */
export interface Take {
  id: string;
  url: string;
}

/** The work going on now. `percent` is the backend's estimate; done of total is a count. */
export interface RunProgress {
  percent: number;
  done: number;
  total: number;
  making: "looks" | "pictures" | "clips" | "final" | "edit";
}

/** One version of the finished video. `note` is what was asked for; "Original" for the first. */
export interface CutOut {
  id: string;
  number: number;
  note: string;
  current: boolean;
}

/** One shot a remake would buy: its new prompt, and what changes in its opening picture first. */
export interface EditShotOut {
  shot_id: string;
  number: number;
  prompt: string;
  picture: string | null;
  price: number;
}

/** The newest typed change to the finished video. */
export interface EditOut {
  id: string;
  status: "proposed" | "rendering" | "done" | "failed" | "refused";
  request: string;
  shots: EditShotOut[];
  quote: number;
  /** The cap the user has to agree to first; null when the price fits. */
  new_cap: number | null;
  /** Credits the account had when this was priced; null when unknown or unlimited (demo). */
  balance?: number | null;
  message: string | null;
}

/** What the user agreed to when they pressed Remake (POST .../edits/:id/confirm). */
export interface ConfirmEdit {
  quote: number;
  new_cap: number | null;
  /** Prompts the user typed over, by shot id. */
  prompts: Record<string, string>;
}

export interface RunOut {
  id: string;
  status: RunStatus;
  idea: string;
  coming_soon_suggestion: string | null;
  /** null for COMING_SOON runs, failed plans and runs made before Phase 2. */
  brief: Brief | null;
  /** Why a FAILED run failed; null otherwise. */
  failure_reason: string | null;
  budget: number;
  final_resolution: string;
  forecast: Forecast | null;
  tally: Tally | null;
  /** The anchor image every shot renders from; null until it exists. */
  anchor_url: string | null;
  anchor_source: AnchorSource;
  /** True only between the anchor being made and the first draft starting, once. */
  anchor_can_regenerate: boolean;
  /** Photos of the main shot, oldest first; they arrive one by one. */
  takes: Take[];
  /** Credits for one more photo, and for one more shot picture. */
  take_price: number;
  still_price: number;
  /** null while nothing is being made. */
  progress: RunProgress | null;
  shots: ShotOut[];
  pause: PauseOut | null;
  video_url: string | null;
  /** Versions of the finished video, oldest first; empty until something was changed. */
  cuts: CutOut[];
  edit: EditOut | null;
  demo_mode: boolean;
}

export interface Health {
  status: string;
  demo_mode: boolean;
  /** True when OPENROUTER_API_KEY is set: the planner and the on-brief check are real. */
  real_planner?: boolean;
  /** The budget a new run starts with (credits). */
  default_budget: number;
}

/** One entry of GET /api/runs: enough to find a run again and go back to it. */
export interface RunSummary {
  id: string;
  /** The first 120 characters of the idea. */
  idea: string;
  status: RunStatus;
  budget: number;
  spent: number;
  created_at: string;
}

export interface PlanSettings {
  budget?: number;
  final_resolution?: FinalResolution;
}

/** What the user saw when they pressed Approve (POST /api/runs/:id/approve). */
export interface ApproveShown {
  budget: number;
  forecast_total: number;
}
