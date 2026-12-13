// Mirrors the backend's JSON exactly (backend/app/api/schemas.py, runs/tally.py,
// forecast/forecast.py). Field names stay snake_case so a response needs no mapping.

export type RunStatus =
  | "COMING_SOON"
  | "PLANNED"
  | "DRAFTING"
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
  draft_url: string | null;
  final_url: string | null;
}

export interface PauseOut {
  /** null when the pause is a frozen ledger rather than a shortfall. */
  needed: number | null;
  reason: string;
}

export interface RunOut {
  id: string;
  status: RunStatus;
  idea: string;
  coming_soon_suggestion: string | null;
  budget: number;
  final_resolution: string;
  forecast: Forecast | null;
  tally: Tally | null;
  shots: ShotOut[];
  pause: PauseOut | null;
  video_url: string | null;
  demo_mode: boolean;
}

export interface Health {
  status: string;
  demo_mode: boolean;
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
