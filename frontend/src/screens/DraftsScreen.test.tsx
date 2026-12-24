import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  acceptAnchor,
  approveShot,
  cancelFeedback,
  confirmFeedback,
  finalizeRun,
  proposeFeedback,
  raiseBudget,
  regenerateAnchor,
  rejectShot,
} from "../api/client";
import type { RunOut, ShotOut, ShotStatus } from "../api/types";
import { makeBrief, makeCheck, makeForecast, makeProposal, makeRun, makeShots, makeTally } from "../test/fixtures";
import { renderStep } from "../test/renderStep";
import { DraftsScreen } from "./DraftsScreen";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  approveShot: vi.fn(),
  rejectShot: vi.fn(),
  raiseBudget: vi.fn(),
  finalizeRun: vi.fn(),
  acceptAnchor: vi.fn(),
  regenerateAnchor: vi.fn(),
  proposeFeedback: vi.fn(),
  confirmFeedback: vi.fn(),
  cancelFeedback: vi.fn(),
}));

const approveShotMock = vi.mocked(approveShot);
const rejectShotMock = vi.mocked(rejectShot);
const raiseBudgetMock = vi.mocked(raiseBudget);
const finalizeRunMock = vi.mocked(finalizeRun);
const acceptAnchorMock = vi.mocked(acceptAnchor);
const regenerateAnchorMock = vi.mocked(regenerateAnchor);
const proposeFeedbackMock = vi.mocked(proposeFeedback);
const confirmFeedbackMock = vi.mocked(confirmFeedback);
const cancelFeedbackMock = vi.mocked(cancelFeedback);

/** The demo shots with the given statuses; a shot with a render gets its URL and an attempt. */
function shotsWith(statuses: ShotStatus[]): ShotOut[] {
  return makeShots().map((shot, index) => {
    const status = statuses[index];
    const rendered = status !== "PENDING" && status !== "DRAFTING" && status !== "FAILED";
    return {
      ...shot,
      status,
      draft_attempts: rendered ? 1 : 0,
      draft_url: rendered ? `/api/media/run-1/${shot.id}.mp4` : null,
    };
  });
}

function draftsRun(statuses: ShotStatus[], overrides: Partial<RunOut> = {}): RunOut {
  return makeRun({
    status: "DRAFTS_READY",
    forecast: makeForecast(),
    shots: shotsWith(statuses),
    ...overrides,
  });
}

/** Budget 300: shot 1 (288, full quality) rendered, shot 2's 192-credit draft did not fit. */
function pausedRun(overrides: Partial<RunOut> = {}): RunOut {
  return draftsRun(["DRAFT_READY", "PENDING", "PENDING"], {
    status: "PAUSED_BUDGET",
    budget: 300,
    tally: makeTally({ spent: 288, remaining: 12 }),
    pause: {
      needed: 192,
      reason: "Next render needs 192 credits but only 12 remain in the budget.",
      stage: "drafts",
      to_finish: 1584,
      cover_next_budget: 480,
      cover_rest_budget: 1872,
    },
    ...overrides,
  });
}

const RENDER_FULL = /^Make the final video/;

describe("DraftsScreen", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("shows every shot as a storyboard strip whose tiles jump to their cards", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFTING"]));

    const strip = screen.getByRole("list", { name: "Shots at a glance" });
    expect(within(strip).getAllByRole("listitem")).toHaveLength(3);
    const link = within(strip).getByRole("link", { name: /Shot 2/ });
    expect(link).toHaveAttribute("href", "#shot-1");
    // The tile's target exists: the card's list item carries that id.
    expect(document.getElementById("shot-1")).toContainElement(
      screen.getByRole("heading", { name: "Shot 2" }),
    );
  });

  it("render full quality disabled until all approved", async () => {
    // A failed shot can't be approved in one go: it must be regenerated first.
    const run = draftsRun(["APPROVED", "FAILED", "APPROVED"]);
    finalizeRunMock.mockResolvedValueOnce({ ...run, status: "FINALIZING" });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    expect(screen.getByRole("button", { name: RENDER_FULL })).toBeDisabled();
    expect(screen.getByText("2 of 3 approved")).toBeInTheDocument();

    context.showRun(draftsRun(["APPROVED", "APPROVED", "APPROVED"]));
    const renderFull = screen.getByRole("button", { name: RENDER_FULL });
    expect(renderFull).toBeEnabled();

    await user.click(renderFull);
    expect(finalizeRunMock).toHaveBeenCalledWith("run-1");
    expect(context.refresh).toHaveBeenCalled();
    expect(await screen.findByText("final screen")).toBeInTheDocument();
  });

  it("says what full quality costs: the backend's finalize_cost", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["APPROVED", "APPROVED", "APPROVED"], {
        forecast: makeForecast({ finalize_cost: 700 }),
      }),
    );
    expect(
      screen.getByRole("button", { name: "Make the final video, 700 credits" }),
    ).toBeInTheDocument();
  });

  it("cards keep to the decision: no per-shot full-quality price or render counts", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));
    const cards = screen.getAllByRole("article");
    // The full-quality total is on the one Approve all button; the cards do not repeat it.
    expect(screen.queryByText(/Full quality next/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Drafts rendered|Full-quality renders/)).not.toBeInTheDocument();
    expect(within(cards[0]).getByText("Full quality")).toBeInTheDocument();
    expect(within(cards[1]).getByText("Draft")).toBeInTheDocument();
  });

  it("approves the remaining shots and renders full quality in one explicit step", async () => {
    const run = draftsRun(["APPROVED", "DRAFT_READY", "DRAFT_READY"]);
    approveShotMock.mockResolvedValueOnce(run).mockResolvedValueOnce(run);
    finalizeRunMock.mockResolvedValueOnce({ ...run, status: "FINALIZING" });
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, run);

    await user.click(
      screen.getByRole("button", {
        name: "Approve all 2 and make the final video, 720 credits",
      }),
    );
    expect(approveShotMock.mock.calls).toEqual([
      ["run-1", "shot-1"],
      ["run-1", "shot-2"],
    ]);
    expect(finalizeRunMock).toHaveBeenCalledWith("run-1");
    expect(await screen.findByText("final screen")).toBeInTheDocument();
  });

  it("with shots left to approve, approve-the-rest is the one primary and render waits out of sight", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["APPROVED", "DRAFT_READY", "DRAFT_READY"]));

    const approveRest = screen.getByRole("button", {
      name: "Approve all 2 and make the final video, 720 credits",
    });
    expect(approveRest).toHaveClass("button--primary");
    expect(approveRest).toBeEnabled();
    expect(screen.queryByRole("button", { name: RENDER_FULL })).not.toBeInTheDocument();
  });

  it("has exactly one primary action while shots wait for review", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));
    const primaries = screen
      .getAllByRole("button")
      .filter((button) => button.classList.contains("button--primary"));
    expect(primaries).toHaveLength(1);
    expect(screen.getByText("0 of 3 approved")).toBeInTheDocument();
  });

  it("once every shot is approved, Render full quality is the primary", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["APPROVED", "APPROVED", "APPROVED"]));

    expect(screen.getByRole("button", { name: "Make the final video, 720 credits" })).toHaveClass(
      "button--primary",
    );
    expect(screen.queryByRole("button", { name: /^Approve all/ })).not.toBeInTheDocument();
  });

  it("after approving a shot, focus moves to the next Approve and the change is announced", async () => {
    const run = draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]);
    approveShotMock.mockResolvedValueOnce(run);
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: "Approve shot 1" }));
    context.showRun(draftsRun(["APPROVED", "DRAFT_READY", "DRAFT_READY"]));

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Approve shot 2" })).toHaveFocus(),
    );
    expect(screen.getByText("Shot 1 approved. 1 of 3 shots approved.")).toBeInTheDocument();
  });

  it("after the last approval, focus moves to Render full quality", async () => {
    const run = draftsRun(["APPROVED", "APPROVED", "DRAFT_READY"]);
    approveShotMock.mockResolvedValueOnce(run);
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: "Approve shot 3" }));
    context.showRun(draftsRun(["APPROVED", "APPROVED", "APPROVED"]));

    await waitFor(() => expect(screen.getByRole("button", { name: RENDER_FULL })).toHaveFocus());
  });

  it("says why a ready shot can't be approved while others still render", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["DRAFT_READY", "DRAFTING", "PENDING"], { status: "DRAFTING" }),
    );
    // Once, under the title, not on every card.
    expect(screen.getByText("1 of 3 ready. Review opens when all are done.")).toBeInTheDocument();
  });

  it("a finished run shows no shot actions, only where to go", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["FINAL_READY", "FINAL_READY", "FINAL_READY"], { status: "FINAL_READY" }),
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See your video" })).toHaveAttribute("href", "/runs/run-1/final");
  });

  it("while full quality renders, the bar says so", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["FINALIZING", "FINAL_READY", "APPROVED"], { status: "FINALIZING" }),
    );
    expect(screen.getByText("All approved. Making the final video.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Redo/ })).not.toBeInTheDocument();
  });

  it("shows the full-quality error when finalizing is refused", async () => {
    finalizeRunMock.mockRejectedValueOnce(
      new ApiError(409, "Every shot must be APPROVED before finalizing"),
    );
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, draftsRun(["APPROVED", "APPROVED", "APPROVED"]));

    await user.click(screen.getByRole("button", { name: RENDER_FULL }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Full quality did not start. Every shot must be APPROVED before finalizing.",
    );
    expect(screen.queryByText("final screen")).not.toBeInTheDocument();
  });

  it("shows one card per shot with its render kind and video", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "PENDING"]));
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(3);

    expect(within(cards[0]).getByText("Full quality")).toBeInTheDocument();
    expect(within(cards[1]).getByText("Draft")).toBeInTheDocument();

    const video = within(cards[1]).getByLabelText("Shot 2 draft");
    expect(video.tagName).toBe("VIDEO");
    expect(video).toHaveAttribute("src", "/api/media/run-1/shot-1.mp4");
    expect(video).toHaveAttribute("controls");
    expect(video).toHaveAttribute("playsinline");
    expect((video as HTMLVideoElement).muted).toBe(true);
    // The model is on the Plan; the review card keeps only what changes here.
    expect(within(cards[1]).queryByText(/^Model/)).not.toBeInTheDocument();

    expect(within(cards[0]).getByText("Ready for review")).toBeInTheDocument();
    expect(within(cards[2]).getByText("Waiting to render")).toBeInTheDocument();
    expect(within(cards[2]).queryByRole("button", { name: /Approve/ })).toBeDisabled();
  });

  it("prices each regenerate from the forecast: the draft, or full quality when skipped", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));
    expect(screen.getByRole("button", { name: "Redo shot 1, 288 credits" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Redo shot 2, 192 credits" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Redo shot 3, 288 credits" })).toBeEnabled();
  });

  it("approve and regenerate call the API for that shot and re-read the run", async () => {
    const run = draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]);
    approveShotMock.mockResolvedValueOnce(run);
    rejectShotMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: "Approve shot 1" }));
    expect(approveShotMock).toHaveBeenCalledWith("run-1", "shot-0");

    await user.click(screen.getByRole("button", { name: "Redo shot 2, 192 credits" }));
    expect(rejectShotMock).toHaveBeenCalledWith("run-1", "shot-1");
    expect(context.refresh).toHaveBeenCalledTimes(2);
  });

  it("disables every shot action while the run is rendering drafts", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["DRAFT_READY", "DRAFTING", "PENDING"], { status: "DRAFTING" }),
    );
    for (const button of screen.getAllByRole("button", { name: /^(Approve|Redo)/ })) {
      expect(button).toBeDisabled();
    }
    expect(screen.getByText("Rendering…")).toBeInTheDocument();
  });

  it("an approved shot shows Approved and offers no Redo", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["APPROVED", "DRAFT_READY", "DRAFT_READY"]));
    const card = screen.getAllByRole("article")[0];
    expect(within(card).getByRole("button", { name: "Shot 1 approved" })).toBeDisabled();
    // Approved is final for review: no Redo beside it.
    expect(within(card).queryByRole("button", { name: /^Redo/ })).not.toBeInTheDocument();
  });

  it("a failed shot says what happened and offers Redo", async () => {
    const run = draftsRun(["DRAFT_READY", "FAILED", "DRAFT_READY"]);
    rejectShotMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, run);
    const card = screen.getAllByRole("article")[1];

    expect(within(card).getByText(/This render failed/)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Approve shot 2" })).toBeDisabled();
    await user.click(within(card).getByRole("button", { name: "Redo shot 2, 192 credits" }));
    expect(rejectShotMock).toHaveBeenCalledWith("run-1", "shot-1");
  });

  it("shows a refused shot action inline", async () => {
    rejectShotMock.mockRejectedValueOnce(
      new ApiError(409, "Only a DRAFT_READY or FAILED shot can be rejected; this one is APPROVED"),
    );
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));

    await user.click(screen.getByRole("button", { name: "Redo shot 1, 288 credits" }));
    const card = screen.getAllByRole("article")[0];
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "Not regenerated. Only a DRAFT_READY or FAILED shot can be rejected; this one is APPROVED.",
    );
  });

  it("paused run shows needed credits and raise form", async () => {
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, pausedRun());
    const notice = screen.getByRole("region", { name: "Paused at the budget cap during drafts" });

    expect(within(notice).getByText(/needs/)).toHaveTextContent(
      "The next render needs 192 credits; 12 left in the 300 budget.",
    );
    // Two explicit choices, worked out by the backend; covering the rest is the default.
    const rest = within(notice).getByRole("radio", { name: /Cover the rest of the plan: 1,872/ });
    const next = within(notice).getByRole("radio", { name: /Cover the next render: 480/ });
    expect(rest).toBeChecked();
    // The rest-of-plan budget spelled out from the backend's own figures (critique F11).
    expect(
      within(notice).getByText("New budget 1,872 = 288 spent + 1,584 still forecast."),
    ).toBeInTheDocument();
    expect(within(notice).getByText(/may pause again/)).toBeInTheDocument();
    expect(
      within(notice).getByRole("button", { name: "Raise budget to 1,872 and continue" }),
    ).toBeEnabled();

    await user.click(next);
    expect(
      within(notice).getByRole("button", { name: "Raise budget to 480 and continue" }),
    ).toBeEnabled();
  });

  it("recomputes the raise choices when the pause changes", () => {
    const context = renderStep("drafts", <DraftsScreen />, pausedRun());
    context.showRun(
      pausedRun({
        budget: 1872,
        pause: {
          needed: 720,
          reason: "Next render needs 720 credits but only 0 remain in the budget.",
          stage: "drafts",
          to_finish: 720,
          cover_next_budget: 2592,
          cover_rest_budget: 2592,
        },
      }),
    );
    // One choice when both cover the same; the button follows the new pause.
    expect(screen.getByRole("button", { name: "Raise budget to 2,592 and continue" })).toBeEnabled();
    expect(screen.queryByRole("radio", { name: /Cover the next render/ })).not.toBeInTheDocument();
  });

  it("while paused, shot actions wait and say why", () => {
    renderStep("drafts", <DraftsScreen />, pausedRun());
    expect(screen.queryByRole("button", { name: /^(Approve|Redo)/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: RENDER_FULL })).not.toBeInTheDocument();
    // The pause notice above says why; no second sentence repeats it.
    expect(screen.getByRole("region", { name: /Paused at the budget cap/ })).toBeInTheDocument();
    expect(screen.queryByText(/once the budget is raised/)).not.toBeInTheDocument();
  });

  it("raise budget calls API with confirm true", async () => {
    const run = pausedRun();
    raiseBudgetMock.mockResolvedValueOnce({ ...run, status: "DRAFTING", budget: 2500, pause: null });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("radio", { name: "Another amount" }));
    const input = screen.getByLabelText("Other budget");
    await user.clear(input);
    await user.type(input, "2500");
    await user.click(screen.getByRole("button", { name: "Raise budget to 2,500 and continue" }));

    expect(raiseBudgetMock).toHaveBeenCalledWith("run-1", 2500, true);
    expect(context.refresh).toHaveBeenCalled();
  });

  it("shows the backend's refusal of a raise inline", async () => {
    raiseBudgetMock.mockRejectedValueOnce(
      new ApiError(422, "A raise must be higher than the current budget of 300 credits."),
    );
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, pausedRun());

    await user.click(screen.getByRole("radio", { name: "Another amount" }));
    const input = screen.getByLabelText("Other budget");
    await user.clear(input);
    await user.type(input, "200");
    await user.click(screen.getByRole("button", { name: "Raise budget to 200 and continue" }));

    const error = await screen.findByRole("alert");
    expect(error).toHaveTextContent(
      "Not raised: A raise must be higher than the current budget of 300 credits.",
    );
    expect(input).toHaveAttribute("aria-invalid", "true");
  });

  it("refuses a budget that is not a whole number without calling the API", async () => {
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, pausedRun());

    await user.click(screen.getByRole("radio", { name: "Another amount" }));
    await user.clear(screen.getByLabelText("Other budget"));
    await user.click(screen.getByRole("button", { name: /^Raise budget/ }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Enter the budget as a whole number of credits.",
    );
    expect(raiseBudgetMock).not.toHaveBeenCalled();
  });

  it("a resume into full quality moves on to the Final step", async () => {
    const run = pausedRun();
    raiseBudgetMock.mockResolvedValueOnce({ ...run, status: "FINALIZING", pause: null });
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: /^Raise budget/ }));
    expect(await screen.findByText("final screen")).toBeInTheDocument();
  });

  it("a frozen ledger offers no raise, only a new run", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      pausedRun({
        tally: makeTally({ spent: 400, overrun: 112 }),
        pause: {
          needed: null,
          reason: "The provider charged more than it quoted, so spending is frozen for this run.",
          stage: "drafts",
          to_finish: null,
          cover_next_budget: null,
          cover_rest_budget: null,
        },
      }),
    );
    expect(
      screen.getByText("The provider charged more than it quoted, so spending is frozen for this run."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start a new run" })).toHaveAttribute("href", "/");
  });

  it("a failed run says so and offers a new run", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["APPROVED", "APPROVED", "APPROVED"], { status: "FAILED" }),
    );
    expect(screen.getByRole("heading", { name: "This run failed" })).toBeInTheDocument();
    // Nothing more can be spent, so no priced button is left standing.
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("before approval it says nothing is made yet", async () => {
    renderStep("drafts", <DraftsScreen />, makeRun({ forecast: makeForecast(), shots: makeShots() }));
    await waitFor(() =>
      expect(screen.getByText("Nothing is made until the plan is approved.")).toBeInTheDocument(),
    );
    expect(screen.queryByRole("button", { name: RENDER_FULL })).not.toBeInTheDocument();
  });
});

// ---- Phase 2: the anchor step, on-brief chips and per-shot feedback ----

function anchorRun(overrides: Partial<RunOut> = {}): RunOut {
  return makeRun({
    status: "ANCHOR_READY",
    brief: makeBrief(),
    forecast: makeForecast({ anchor: 5 }),
    shots: makeShots(),
    anchor_url: "/api/media/run-1/anchor.png",
    anchor_can_regenerate: true,
    ...overrides,
  });
}

/** Shot 2 (index 1) flagged: the lighthouse is missing. The brief and its covers are set. */
function flaggedRun(shotOverrides: Partial<ShotOut> = {}): RunOut {
  const run = draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"], {
    brief: makeBrief(),
    anchor_url: "/api/media/run-1/anchor.png",
  });
  run.shots[1] = {
    ...run.shots[1],
    covers: ["m1", "m2"],
    check: makeCheck(),
    ...shotOverrides,
  };
  return run;
}

describe("DraftsScreen: anchor step", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("making the first frame: says so, with no actions", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      makeRun({ status: "DRAFTING", forecast: makeForecast({ anchor: 5 }), shots: makeShots() }),
    );
    expect(screen.getByText("Making the first frame…")).toBeInTheDocument();
    expect(screen.queryByRole("article")).not.toBeInTheDocument();
  });

  it("Use this image accepts the anchor and re-reads the run", async () => {
    const run = anchorRun();
    acceptAnchorMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: "Use this image, 768 credits" }));
    expect(acceptAnchorMock).toHaveBeenCalledWith("run-1");
    expect(context.refresh).toHaveBeenCalled();
  });

  it("Make a new one regenerates the anchor, and is gone once it was used", async () => {
    const run = anchorRun();
    regenerateAnchorMock.mockResolvedValueOnce({ ...run, status: "DRAFTING", anchor_url: null });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: "Make a new one, 5 credits" }));
    expect(regenerateAnchorMock).toHaveBeenCalledWith("run-1");
    expect(context.refresh).toHaveBeenCalled();

    context.showRun(anchorRun({ anchor_can_regenerate: false }));
    expect(screen.queryByRole("button", { name: /Make a new one/ })).not.toBeInTheDocument();
  });
});

describe("DraftsScreen: a refused anchor action re-reads the run", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it.each([409, 502])("a %i on Use this image refreshes and says why", async (status) => {
    acceptAnchorMock.mockRejectedValueOnce(new ApiError(status, "The run changed."));
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, anchorRun());

    await user.click(screen.getByRole("button", { name: "Use this image, 768 credits" }));
    expect(await screen.findByText(/Not accepted\. The run changed\./)).toBeInTheDocument();
    expect(context.refresh).toHaveBeenCalled();
  });

  it.each([409, 502])("a %i on Make a new one refreshes and says why", async (status) => {
    regenerateAnchorMock.mockRejectedValueOnce(new ApiError(status, "Already used."));
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, anchorRun());

    await user.click(screen.getByRole("button", { name: "Make a new one, 5 credits" }));
    expect(await screen.findByText(/No new image\. Already used\./)).toBeInTheDocument();
    expect(context.refresh).toHaveBeenCalled();
  });
});

describe("DraftsScreen: on-brief chips and feedback", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("a flagged shot says what is missing, on its own card", () => {
    renderStep("drafts", <DraftsScreen />, flaggedRun());
    // Flagged shots come first.
    const card = screen.getAllByRole("article")[0];
    expect(within(card).getByRole("heading", { name: "Shot 2" })).toBeInTheDocument();
    expect(within(card).getByText("The lighthouse at night missing")).toBeInTheDocument();
    // Unflagged, unchecked shots stay quiet.
    expect(within(screen.getAllByRole("article")[1]).getByText("Not checked")).toBeInTheDocument();
  });

  it("feedback shows old and new prompt and the price before spending", () => {
    renderStep("drafts", <DraftsScreen />, flaggedRun({ proposal: makeProposal({ source: "check" }) }));
    const card = screen.getAllByRole("article")[0];
    expect(card).toHaveTextContent(/The lighthouse fills the frame at night/);
    expect(within(card).getByRole("button", { name: "Apply fix, 192 credits" })).toBeInTheDocument();
    expect(confirmFeedbackMock).not.toHaveBeenCalled();
  });

  it("an open proposal hides Redo, so Apply is the one way to re-render", () => {
    renderStep("drafts", <DraftsScreen />, flaggedRun({ proposal: makeProposal({ source: "check" }) }));
    const card = screen.getAllByRole("article")[0];
    expect(within(card).queryByRole("button", { name: /^Redo/ })).not.toBeInTheDocument();
    expect(within(card).getByRole("button", { name: /^Approve shot 2/ })).toBeInTheDocument();
    // The other shots keep theirs.
    expect(within(screen.getAllByRole("article")[1]).getByRole("button", { name: /^Redo/ })).toBeInTheDocument();
  });

  it("proposing feedback sends the text and re-reads the run", async () => {
    proposeFeedbackMock.mockResolvedValueOnce(makeProposal());
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, flaggedRun());
    const card = screen.getAllByRole("article")[0];

    await user.click(within(card).getByRole("button", { name: "Ask for a change" }));
    await user.type(within(card).getByRole("textbox", { name: /What should change/ }), "Make the lighthouse bigger");
    await user.click(within(card).getByRole("button", { name: "Suggest a change" }));
    expect(proposeFeedbackMock).toHaveBeenCalledWith("run-1", "shot-1", "Make the lighthouse bigger");
    expect(context.refresh).toHaveBeenCalled();
  });

  it("confirm sends the quoted price", async () => {
    confirmFeedbackMock.mockResolvedValueOnce(flaggedRun());
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, flaggedRun({ proposal: makeProposal({ quote: 192 }) }));

    await user.click(screen.getByRole("button", { name: "Apply change, 192 credits" }));
    expect(confirmFeedbackMock).toHaveBeenCalledWith("run-1", "shot-1", "change-1", 192);
    expect(context.refresh).toHaveBeenCalled();
  });

  it("a 409 on confirm reloads the proposal and shows the new price", async () => {
    confirmFeedbackMock.mockRejectedValueOnce(new ApiError(409, "The price changed."));
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, flaggedRun({ proposal: makeProposal({ quote: 192 }) }));

    await user.click(screen.getByRole("button", { name: "Apply change, 192 credits" }));
    expect(context.refresh).toHaveBeenCalled();
    // RunLayout's refresh brings the proposal with its new quote.
    context.showRun(flaggedRun({ proposal: makeProposal({ quote: 240 }) }));
    expect(await screen.findByText(/The price changed to 240/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apply change, 240 credits" })).toBeInTheDocument();
  });

  it("an approved shot offers no feedback, even with a stale open proposal", () => {
    const run = flaggedRun({ status: "APPROVED", proposal: makeProposal({ source: "check" }) });
    renderStep("drafts", <DraftsScreen />, run);
    const card = screen.getAllByRole("article")[1];
    expect(within(card).getByRole("heading", { name: "Shot 2" })).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: /^Apply/ })).not.toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Ask for a change" })).not.toBeInTheDocument();
    // The ready shots still can.
    expect(within(screen.getAllByRole("article")[0]).getByRole("button", { name: "Ask for a change" })).toBeEnabled();
  });

  it("a failed shot is regenerated, not given feedback (it has no draft to comment on)", () => {
    const run = draftsRun(["DRAFT_READY", "FAILED", "DRAFT_READY"], { brief: makeBrief() });
    renderStep("drafts", <DraftsScreen />, run);
    const card = screen.getAllByRole("article")[1];
    expect(within(card).queryByRole("button", { name: "Ask for a change" })).not.toBeInTheDocument();
    expect(within(card).getByRole("button", { name: /^Redo/ })).toBeInTheDocument();
  });

  it("cancel keeps the old prompt and calls the cancel route", async () => {
    cancelFeedbackMock.mockResolvedValueOnce(undefined);
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, flaggedRun({ proposal: makeProposal() }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(cancelFeedbackMock).toHaveBeenCalledWith("run-1", "shot-1", "change-1");
    expect(context.refresh).toHaveBeenCalled();
  });

  it("puts flagged shots first, the rest in shot order", () => {
    const run = flaggedRun();
    run.shots[2] = { ...run.shots[2], covers: ["m1", "m2"], check: makeCheck() };
    renderStep("drafts", <DraftsScreen />, run);
    const titles = screen.getAllByRole("article").map(
      (card) => within(card).getByRole("heading").textContent,
    );
    expect(titles).toEqual(["Shot 2", "Shot 3", "Shot 1"]);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("2 shots need a fix");
  });

  it("with a flagged shot, its fix is the one primary and Approve all steps back", () => {
    renderStep("drafts", <DraftsScreen />, flaggedRun({ proposal: makeProposal({ source: "check" }) }));
    const primaries = screen
      .getAllByRole("button")
      .filter((button) => button.classList.contains("button--primary"));
    expect(primaries).toHaveLength(1);
    expect(primaries[0]).toHaveAccessibleName("Apply fix, 192 credits");
    const approveAll = screen.getByRole("button", { name: /^Approve all 3/ });
    expect(approveAll).not.toHaveClass("button--primary");
    expect(approveAll).toHaveTextContent("Approve all as they are");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("One shot needs a fix");
  });

  it("a flagged shot with no suggested fix makes its Redo the primary", () => {
    renderStep("drafts", <DraftsScreen />, flaggedRun());
    const primaries = screen
      .getAllByRole("button")
      .filter((button) => button.classList.contains("button--primary"));
    expect(primaries).toHaveLength(1);
    expect(primaries[0]).toHaveAccessibleName("Redo shot 2, 192 credits");
  });

  it("with nothing flagged, Approve all · make final is the primary at the top", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));
    const approveAll = screen.getByRole("button", {
      name: "Approve all 3 and make the final video, 720 credits",
    });
    expect(approveAll).toHaveClass("button--primary");
    expect(approveAll).toHaveTextContent("Approve all · make final720");
    // It comes before the first shot.
    const firstShot = screen.getAllByRole("article")[0];
    expect(approveAll.compareDocumentPosition(firstShot) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});
