import type { RunOut, RunStatus } from "../api/types";
import { makingFirstFrame } from "./anchor";
import { STEPS, type StepSlug, runStepSlug } from "../steps";
import { formatCredits } from "./format";

/**
 * Wayfinding, worked out in one pure place: which step a run's work is on, how far along
 * the step nav is, and the spoken status line and the way back to where the work is. Every figure is the backend's
 * (shot statuses, the pause's `needed`, the approved resolution); this only counts and words.
 */

/** The planner failed, so there is no plan, no drafts and nothing spent. */
export function planFailed(run: Pick<RunOut, "status" | "forecast">): boolean {
  return run.status === "FAILED" && !run.forecast;
}

/** The step where the run's work is now. A pause during full quality sits on Final. */
export function stageOf(run: Pick<RunOut, "status" | "pause" | "forecast">): StepSlug {
  if (planFailed(run)) return "plan";
  if (run.status === "PAUSED_BUDGET" && run.pause?.stage === "full_quality") return "final";
  return runStepSlug(run.status);
}

/** What the backend is doing: drives the live dot (working pulses, waiting holds still). */
export type Activity = "working" | "waiting" | "paused" | "done" | "stopped";

/**
 * The bar's right side. `go` is a primary link (the screen you are on has no primary of
 * its own then); `focus` points at the primary the screen already has; `none` only states it.
 */
export type NextAction =
  | { kind: "go"; to: StepSlug | "new"; label: string }
  | { kind: "focus"; target: string; label: string }
  | { kind: "none"; label: string };

export interface NowNext {
  activity: Activity;
  now: string;
  next: NextAction;
}

function clips(count: number): string {
  return count === 1 ? "1 clip" : `${count} clips`;
}

function label(slug: StepSlug): string {
  return STEPS.find((step) => step.slug === slug)?.label ?? slug;
}

const NEW_RUN: NextAction = { kind: "go", to: "new", label: "Start a new run" };

/** What is happening now (spoken) and what to do next, for a run seen from the step `here`. */
export function nowNext(run: RunOut, here: StepSlug): NowNext {
  const stage = stageOf(run);
  const total = run.shots.length;
  const count = (...statuses: string[]) =>
    run.shots.filter((shot) => statuses.includes(shot.status)).length;
  const goToStage: NextAction = { kind: "go", to: stage, label: `Go to ${label(stage)}` };

  switch (run.status) {
    case "PLANNED":
      return {
        activity: "waiting",
        now: "Your plan is ready. Nothing is spent yet",
        next:
          here === "plan"
            ? { kind: "focus", target: "approve-button", label: "Check the cost, then approve" }
            : goToStage,
      };
    case "COMING_SOON":
      return {
        activity: "stopped",
        now: "This idea needs a format that is coming soon",
        next: { kind: "go", to: "new", label: "Try another idea" },
      };
    case "DRAFTING": {
      if (makingFirstFrame(run)) {
        return {
          activity: "working",
          now: "Making the first frame",
          next:
            here === "drafts"
              ? { kind: "none", label: "Then you check it before any clip is made" }
              : goToStage,
        };
      }
      if (run.progress?.making === "pictures") {
        return {
          activity: "working",
          now: `Making a picture of each shot (${run.progress.done} of ${total} ready)`,
          next:
            here === "drafts"
              ? { kind: "none", label: "Then you check them before any clip is made" }
              : goToStage,
        };
      }
      const making = count("PENDING", "DRAFTING");
      const ready = count("DRAFT_READY", "APPROVED");
      return {
        activity: "working",
        now: `Making ${clips(making)} (${ready} of ${total} ready)`,
        next: here === "drafts" ? { kind: "none", label: "Then you review each clip" } : goToStage,
      };
    }
    case "ANCHOR_READY":
      return {
        activity: "waiting",
        now: "Your anchor image is ready. Check it before any clip is made",
        next:
          here === "drafts"
            ? { kind: "focus", target: "anchor-accept", label: "Check the image, then go on" }
            : goToStage,
      };
    case "PREVIEWS_READY":
      return {
        activity: "waiting",
        now: "A picture of each shot is ready. Check them before any clip is made",
        next:
          here === "drafts"
            ? { kind: "focus", target: "previews-accept", label: "Check the pictures, then go on" }
            : goToStage,
      };
    case "DRAFTS_READY": {
      const approved = count("APPROVED");
      return {
        activity: "waiting",
        now: `Waiting for you (${approved} of ${total} clips approved)`,
        next:
          here === "drafts"
            ? {
                kind: "focus",
                target: "finalize",
                label: total > 0 && approved === total ? "Render full quality" : "Approve or redo each clip",
              }
            : goToStage,
      };
    }
    case "PAUSED_BUDGET": {
      const pause = run.pause;
      const frozen =
        (run.tally?.overrun ?? 0) > 0 ||
        pause?.needed == null ||
        pause.cover_next_budget == null ||
        pause.cover_rest_budget == null;
      if (frozen) {
        return { activity: "stopped", now: "Paused: spending on this run is frozen", next: NEW_RUN };
      }
      // Drafts and Final both show the pause notice with its raise form.
      const showsNotice = here === "drafts" || here === "final";
      return {
        activity: "paused",
        now: `Paused: the next clip needs ${formatCredits(pause.needed ?? 0)} credits`,
        next: showsNotice
          ? { kind: "focus", target: "pause-form", label: "Raise the budget" }
          : goToStage,
      };
    }
    case "FINALIZING":
      return {
        activity: "working",
        now: `Making the final video at ${run.final_resolution} (${count("FINAL_READY")} of ${total} clips done)`,
        next: here === "final" ? { kind: "none", label: "Then you download it" } : goToStage,
      };
    case "FINAL_READY":
      if (run.edit?.status === "rendering") {
        return {
          activity: "working",
          now: "Changing your video. The last version stays until it is done",
          next: here === "final" ? { kind: "none", label: "Then you watch it" } : goToStage,
        };
      }
      return {
        activity: "done",
        now: "Done: your video is ready",
        next:
          here === "final"
            ? { kind: "none", label: "Download your MP4" }
            : { kind: "go", to: "final", label: "See your video" },
      };
    case "FAILED":
      if (planFailed(run)) {
        return {
          activity: "stopped",
          now: "The plan didn't work. Nothing was spent",
          next: here === "plan" ? { kind: "none", label: "Try again" } : goToStage,
        };
      }
      return {
        activity: "stopped",
        now: "Stopped: this run failed. Nothing more is spent",
        next: NEW_RUN,
      };
  }
}

export type StepState = "done" | "current" | "upcoming";

/**
 * Progress for the step nav. Before any run, Idea is the current step.
 */
export function stepStates(
  run: { status: RunStatus; stage: StepSlug } | null,
): Record<StepSlug, StepState> {
  const currentIndex = run
    ? STEPS.findIndex((step) => step.slug === run.stage)
    : 0;
  const states = {} as Record<StepSlug, StepState>;
  STEPS.forEach((step, index) => {
    states[step.slug] = index < currentIndex ? "done" : index === currentIndex ? "current" : "upcoming";
  });
  return states;
}
