import type { RunStatus } from "./api/types";

/** The five steps of a run, in order. The slug is the URL segment under /runs/:id/. */
export const STEPS = [
  { slug: "idea", label: "Idea" },
  { slug: "plan", label: "Plan" },
  { slug: "drafts", label: "Drafts" },
  { slug: "final", label: "Final" },
  { slug: "export", label: "Export" },
] as const;

export type StepSlug = (typeof STEPS)[number]["slug"];

/**
 * The step a run's status belongs on, so a link to an earlier run opens where the
 * work is: the plan before approval, the drafts while they render or wait for review,
 * and so on. A paused or failed run opens on Drafts, where its message is shown.
 */
const STEP_FOR_STATUS: Record<RunStatus, StepSlug> = {
  COMING_SOON: "plan",
  PLANNED: "plan",
  DRAFTING: "drafts",
  ANCHOR_READY: "drafts",
  DRAFTS_READY: "drafts",
  PAUSED_BUDGET: "drafts",
  FAILED: "drafts",
  FINALIZING: "final",
  // A finished run opens on Final, where its video plays; Export is one click on.
  FINAL_READY: "final",
};

export function runStepPath(id: string, status: RunStatus): string {
  return `/runs/${encodeURIComponent(id)}/${STEP_FOR_STATUS[status]}`;
}

/** The slug of the step a run's status belongs on: where the run's work is now. */
export function runStepSlug(status: RunStatus): StepSlug {
  return STEP_FOR_STATUS[status];
}

/** The label of the step a run's status belongs on, e.g. "Final" while it finalizes. */
export function runStepLabel(status: RunStatus): string {
  const slug = STEP_FOR_STATUS[status];
  return STEPS.find((step) => step.slug === slug)?.label ?? slug;
}
