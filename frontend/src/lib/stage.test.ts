import { describe, expect, it } from "vitest";
import type { RunOut, RunStatus, ShotStatus } from "../api/types";
import { makeForecast, makeRun, makeShots, makeTally } from "../test/fixtures";
import { type StepSlug, STEPS } from "../steps";
import { nowNext, stageOf, stepStates } from "./stage";

function withShots(statuses: ShotStatus[], overrides: Partial<RunOut> = {}): RunOut {
  const shots = makeShots().map((shot, i) => ({ ...shot, status: statuses[i] ?? shot.status }));
  return makeRun({ shots, ...overrides });
}

const PAUSE = {
  needed: 192,
  reason: "Next render needs 192 credits but only 108 are left in the budget",
  stage: "drafts" as const,
  to_finish: 1680,
  cover_next_budget: 384,
  cover_rest_budget: 1872,
};

describe("stageOf: the step where a run's work is", () => {
  it.each<[RunStatus, StepSlug]>([
    ["PLANNED", "plan"],
    ["COMING_SOON", "plan"],
    ["DRAFTING", "drafts"],
    ["DRAFTS_READY", "drafts"],
    ["PAUSED_BUDGET", "drafts"],
    ["FAILED", "drafts"], // while rendering; a failed plan is below
    ["FINALIZING", "final"],
    ["FINAL_READY", "final"],
  ])("%s is on %s", (status, slug) => {
    expect(stageOf(makeRun({ status, forecast: makeForecast(), pause: status === "PAUSED_BUDGET" ? PAUSE : null }))).toBe(slug);
  });

  it("a run that failed before it had a plan is on Plan", () => {
    expect(stageOf(makeRun({ status: "FAILED", forecast: null }))).toBe("plan");
  });

  it("a pause during full quality is on Final", () => {
    const run = makeRun({ status: "PAUSED_BUDGET", pause: { ...PAUSE, stage: "full_quality" } });
    expect(stageOf(run)).toBe("final");
  });
});

describe("nowNext: what is happening now and what you do next", () => {
  it("PLANNED: the plan waits for approval; on Plan it points at Approve", () => {
    const run = makeRun({ status: "PLANNED" });
    expect(nowNext(run, "plan")).toEqual({
      activity: "waiting",
      now: "Your plan is ready. Nothing is spent yet",
      next: { kind: "focus", target: "approve-button", label: "Check the cost, then approve" },
    });
    expect(nowNext(run, "drafts").next).toEqual({ kind: "go", to: "plan", label: "Go to Plan" });
  });

  it("COMING_SOON: offers a new idea from any step", () => {
    const answer = nowNext(makeRun({ status: "COMING_SOON" }), "plan");
    expect(answer.activity).toBe("stopped");
    expect(answer.now).toBe("This idea needs a format that is coming soon");
    expect(answer.next).toEqual({ kind: "go", to: "new", label: "Try another idea" });
  });

  it("DRAFTING: counts the clips being made and the ones ready", () => {
    const run = withShots(["DRAFT_READY", "DRAFTING", "PENDING"], { status: "DRAFTING" });
    expect(nowNext(run, "drafts")).toEqual({
      activity: "working",
      now: "Making 2 clips (1 of 3 ready)",
      next: { kind: "none", label: "Then you review each clip" },
    });
    expect(nowNext(run, "plan").next).toEqual({ kind: "go", to: "drafts", label: "Go to Drafts" });
  });

  it("DRAFTING with no anchor image yet: the first frame is being made", () => {
    const run = withShots(["PENDING", "PENDING", "PENDING"], {
      status: "DRAFTING",
      forecast: makeForecast({ anchor: 5 }),
    });
    expect(nowNext(run, "drafts")).toEqual({
      activity: "working",
      now: "Making the first frame",
      next: { kind: "none", label: "Then you check it before any clip is made" },
    });
  });

  it("ANCHOR_READY: the next step is a pointer at Use this image", () => {
    const run = withShots(["PENDING", "PENDING", "PENDING"], {
      status: "ANCHOR_READY",
      anchor_url: "/a.png",
    });
    expect(nowNext(run, "drafts").next).toEqual({
      kind: "focus",
      target: "anchor-accept",
      label: "Check the image, then go on",
    });
    expect(nowNext(run, "plan").next).toEqual({ kind: "go", to: "drafts", label: "Go to Drafts" });
  });

  it("DRAFTING one regenerated clip says one clip", () => {
    const run = withShots(["APPROVED", "DRAFTING", "DRAFT_READY"], { status: "DRAFTING" });
    expect(nowNext(run, "drafts").now).toBe("Making 1 clip (2 of 3 ready)");
  });

  it("DRAFTS_READY: waits for you to approve or redo each clip", () => {
    const run = withShots(["DRAFT_READY", "APPROVED", "DRAFT_READY"], { status: "DRAFTS_READY" });
    expect(nowNext(run, "drafts")).toEqual({
      activity: "waiting",
      now: "Waiting for you (1 of 3 clips approved)",
      next: { kind: "focus", target: "finalize", label: "Approve or redo each clip" },
    });
    expect(nowNext(run, "final").next).toEqual({ kind: "go", to: "drafts", label: "Go to Drafts" });
  });

  it("DRAFTS_READY with every clip approved: next is full quality", () => {
    const run = withShots(["APPROVED", "APPROVED", "APPROVED"], { status: "DRAFTS_READY" });
    expect(nowNext(run, "drafts").next).toEqual({
      kind: "focus",
      target: "finalize",
      label: "Render full quality",
    });
  });

  it("PAUSED_BUDGET: names what the next clip needs and points at the raise", () => {
    const run = makeRun({ status: "PAUSED_BUDGET", pause: PAUSE });
    expect(nowNext(run, "drafts")).toEqual({
      activity: "paused",
      now: "Paused: the next clip needs 192 credits",
      next: { kind: "focus", target: "pause-form", label: "Raise the budget" },
    });
    // Final shows the same pause notice, so it points there too.
    expect(nowNext(run, "final").next.kind).toBe("focus");
    expect(nowNext(run, "plan").next).toEqual({ kind: "go", to: "drafts", label: "Go to Drafts" });
  });

  it("PAUSED_BUDGET with a frozen ledger: nothing to raise, start again", () => {
    const run = makeRun({
      status: "PAUSED_BUDGET",
      pause: { ...PAUSE, needed: null, cover_next_budget: null, cover_rest_budget: null },
      tally: makeTally({ overrun: 40 }),
    });
    expect(nowNext(run, "drafts")).toEqual({
      activity: "stopped",
      now: "Paused: spending on this run is frozen",
      next: { kind: "go", to: "new", label: "Start a new run" },
    });
  });

  it("FINALIZING: making the final video at the approved resolution", () => {
    const run = withShots(["FINAL_READY", "FINALIZING", "APPROVED"], {
      status: "FINALIZING",
      final_resolution: "1080p",
    });
    expect(nowNext(run, "final")).toEqual({
      activity: "working",
      now: "Making the final video at 1080p (1 of 3 clips done)",
      next: { kind: "none", label: "Then you download it" },
    });
    expect(nowNext(run, "drafts").next).toEqual({ kind: "go", to: "final", label: "Go to Final" });
  });

  it("FINAL_READY: done; Final already holds the download", () => {
    const run = makeRun({ status: "FINAL_READY", tally: makeTally({ closed: true }) });
    expect(nowNext(run, "final")).toEqual({
      activity: "done",
      now: "Done: your video is ready",
      next: { kind: "none", label: "Download your MP4" },
    });
    expect(nowNext(run, "plan").next).toEqual({ kind: "go", to: "final", label: "See your video" });
  });

  it("FAILED without a plan: Plan itself has the way on, other steps lead there", () => {
    const run = makeRun({ status: "FAILED", forecast: null, tally: null });
    expect(nowNext(run, "plan")).toEqual({
      activity: "stopped",
      now: "The plan didn't work. Nothing was spent",
      next: { kind: "none", label: "Try again" },
    });
    expect(nowNext(run, "drafts").next).toEqual({ kind: "go", to: "plan", label: "Go to Plan" });
  });

  it("FAILED: says it stopped and offers a new run", () => {
    const answer = nowNext(makeRun({ status: "FAILED", forecast: makeForecast() }), "drafts");
    expect(answer).toEqual({
      activity: "stopped",
      now: "Stopped: this run failed. Nothing more is spent",
      next: { kind: "go", to: "new", label: "Start a new run" },
    });
  });
});

describe("stepStates: progress in the step nav", () => {
  it("before any run: Idea is now, the rest are still to come", () => {
    expect(stepStates(null)).toEqual({
      idea: "current",
      plan: "upcoming",
      drafts: "upcoming",
      final: "upcoming",
    });
  });

  it("steps before the run's stage are done, later ones still to come", () => {
    expect(stepStates({ status: "DRAFTS_READY", stage: "drafts" })).toEqual({
      idea: "done",
      plan: "done",
      drafts: "current",
      final: "upcoming",
    });
  });

  it("a finished run has every making step done and Final open", () => {
    expect(stepStates({ status: "FINAL_READY", stage: "final" })).toEqual({
      idea: "done",
      plan: "done",
      drafts: "done",
      final: "current",
    });
  });

  it("covers every step for every status", () => {
    const statuses: RunStatus[] = [
      "PLANNED",
      "COMING_SOON",
      "DRAFTING",
      "DRAFTS_READY",
      "PAUSED_BUDGET",
      "FINALIZING",
      "FINAL_READY",
      "FAILED",
    ];
    for (const status of statuses) {
      const states = stepStates({ status, stage: stageOf(makeRun({ status, pause: PAUSE })) });
      expect(Object.keys(states)).toEqual(STEPS.map((step) => step.slug));
      expect(Object.values(states).filter((state) => state === "current")).toHaveLength(1);
    }
  });
});
