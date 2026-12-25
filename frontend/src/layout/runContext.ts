import { useOutletContext } from "react-router-dom";
import type { RunOut, RunStatus } from "../api/types";

/** What a run step screen receives from RunLayout. */
export interface RunContext {
  run: RunOut;
  refresh: () => Promise<void>;
  /** The account's monthly credits (remembered in this browser), shown in the tally. */
  monthlyCredits: number | undefined;
  setMonthlyCredits: (credits: number | undefined) => void;
}

export function useRunContext(): RunContext {
  return useOutletContext<RunContext>();
}

/** Plain-words names for run statuses, read out when a render moves on. */
export const STATUS_LABELS: Record<RunStatus, string> = {
  COMING_SOON: "Coming soon",
  PLANNED: "Planned, waiting for approval",
  DRAFTING: "Rendering drafts",
  ANCHOR_READY: "Anchor image ready for your OK",
  PREVIEWS_READY: "Shot pictures ready for your OK",
  DRAFTS_READY: "Drafts ready for review",
  FINALIZING: "Rendering full quality",
  FINAL_READY: "Final video ready",
  PAUSED_BUDGET: "Paused at the budget cap",
  FAILED: "Failed",
};
