import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, approveShot, finalizeRun, raiseBudget, rejectShot } from "../api/client";
import type { RunOut, ShotOut, ShotStatus } from "../api/types";
import { makeForecast, makeRun, makeShots, makeTally } from "../test/fixtures";
import { renderStep } from "../test/renderStep";
import { DraftsScreen } from "./DraftsScreen";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  approveShot: vi.fn(),
  rejectShot: vi.fn(),
  raiseBudget: vi.fn(),
  finalizeRun: vi.fn(),
}));

const approveShotMock = vi.mocked(approveShot);
const rejectShotMock = vi.mocked(rejectShot);
const raiseBudgetMock = vi.mocked(raiseBudget);
const finalizeRunMock = vi.mocked(finalizeRun);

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
    },
    ...overrides,
  });
}

const RENDER_FULL = /^Render full quality/;

describe("DraftsScreen", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("render full quality disabled until all approved", async () => {
    const run = draftsRun(["APPROVED", "DRAFT_READY", "APPROVED"]);
    finalizeRunMock.mockResolvedValueOnce({ ...run, status: "FINALIZING" });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    expect(screen.getByRole("button", { name: RENDER_FULL })).toBeDisabled();
    expect(screen.getByText(/2 of 3 shots approved/)).toBeInTheDocument();

    context.showRun(draftsRun(["APPROVED", "APPROVED", "APPROVED"]));
    const renderFull = screen.getByRole("button", { name: RENDER_FULL });
    expect(renderFull).toBeEnabled();

    await user.click(renderFull);
    expect(finalizeRunMock).toHaveBeenCalledWith("run-1");
    expect(context.refresh).toHaveBeenCalled();
    expect(await screen.findByText("final screen")).toBeInTheDocument();
  });

  it("says what full quality costs: only the drafted shots render again", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["APPROVED", "APPROVED", "APPROVED"]));
    // forecast.shots: shot 2 drafted (full 720); shots 1 and 3 are already full quality.
    expect(
      screen.getByRole("button", { name: "Render full quality, 720 credits" }),
    ).toBeInTheDocument();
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

  it("shows one card per shot with its render kind, video and attempts", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "PENDING"]));
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(3);

    expect(within(cards[0]).getByText("Full quality, draft skipped")).toBeInTheDocument();
    expect(within(cards[1]).getByText("Draft")).toBeInTheDocument();

    const video = within(cards[1]).getByLabelText("Shot 2 draft");
    expect(video.tagName).toBe("VIDEO");
    expect(video).toHaveAttribute("src", "/api/media/run-1/shot-1.mp4");
    expect(video).toHaveAttribute("controls");
    expect(video).toHaveAttribute("playsinline");
    expect((video as HTMLVideoElement).muted).toBe(true);
    expect(within(cards[1]).getByText(/Attempts/)).toHaveTextContent("Attempts 1");

    expect(within(cards[0]).getByText("Ready for review")).toBeInTheDocument();
    expect(within(cards[2]).getByText("Waiting to render")).toBeInTheDocument();
    expect(within(cards[2]).queryByRole("button", { name: /Approve/ })).toBeDisabled();
  });

  it("prices each regenerate from the forecast: the draft, or full quality when skipped", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));
    expect(screen.getByRole("button", { name: "Regenerate shot 1, 288 credits" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Regenerate shot 2, 192 credits" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Regenerate shot 3, 288 credits" })).toBeEnabled();
  });

  it("approve and regenerate call the API for that shot and re-read the run", async () => {
    const run = draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]);
    approveShotMock.mockResolvedValueOnce(run);
    rejectShotMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    await user.click(screen.getByRole("button", { name: "Approve shot 1" }));
    expect(approveShotMock).toHaveBeenCalledWith("run-1", "shot-0");

    await user.click(screen.getByRole("button", { name: "Regenerate shot 2, 192 credits" }));
    expect(rejectShotMock).toHaveBeenCalledWith("run-1", "shot-1");
    expect(context.refresh).toHaveBeenCalledTimes(2);
  });

  it("disables every shot action while the run is rendering drafts", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["DRAFT_READY", "DRAFTING", "PENDING"], { status: "DRAFTING" }),
    );
    for (const button of screen.getAllByRole("button", { name: /^(Approve|Regenerate)/ })) {
      expect(button).toBeDisabled();
    }
    expect(screen.getByText("Rendering…")).toBeInTheDocument();
  });

  it("an approved shot shows Approved and cannot be regenerated", () => {
    renderStep("drafts", <DraftsScreen />, draftsRun(["APPROVED", "DRAFT_READY", "DRAFT_READY"]));
    const card = screen.getAllByRole("article")[0];
    expect(within(card).getByRole("button", { name: "Shot 1 approved" })).toBeDisabled();
    expect(within(card).getByRole("button", { name: /^Regenerate/ })).toBeDisabled();
  });

  it("a failed shot says what happened and offers Regenerate", async () => {
    const run = draftsRun(["DRAFT_READY", "FAILED", "DRAFT_READY"]);
    rejectShotMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, run);
    const card = screen.getAllByRole("article")[1];

    expect(within(card).getByText(/This render failed/)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Approve shot 2" })).toBeDisabled();
    await user.click(within(card).getByRole("button", { name: "Regenerate shot 2, 192 credits" }));
    expect(rejectShotMock).toHaveBeenCalledWith("run-1", "shot-1");
  });

  it("shows a refused shot action inline", async () => {
    rejectShotMock.mockRejectedValueOnce(
      new ApiError(409, "Only a DRAFT_READY or FAILED shot can be rejected; this one is APPROVED"),
    );
    const user = userEvent.setup();
    renderStep("drafts", <DraftsScreen />, draftsRun(["DRAFT_READY", "DRAFT_READY", "DRAFT_READY"]));

    await user.click(screen.getByRole("button", { name: "Regenerate shot 1, 288 credits" }));
    const card = screen.getAllByRole("article")[0];
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "Not regenerated. Only a DRAFT_READY or FAILED shot can be rejected; this one is APPROVED.",
    );
  });

  it("paused run shows needed credits and raise form", () => {
    renderStep("drafts", <DraftsScreen />, pausedRun());
    const notice = screen.getByRole("region", { name: "Paused at the budget cap" });

    expect(within(notice).getByText(/needs/)).toHaveTextContent(
      "The next render needs 192 credits; 12 remain in the 300 budget.",
    );
    // Prefilled with a budget that covers the need: 300 + 192 − 12.
    expect(within(notice).getByLabelText("New budget")).toHaveValue(480);
    expect(
      within(notice).getByRole("button", { name: "Raise budget to 480 and continue" }),
    ).toBeEnabled();
  });

  it("raise budget calls API with confirm true", async () => {
    const run = pausedRun();
    raiseBudgetMock.mockResolvedValueOnce({ ...run, status: "DRAFTING", budget: 2500, pause: null });
    const user = userEvent.setup();
    const context = renderStep("drafts", <DraftsScreen />, run);

    const input = screen.getByLabelText("New budget");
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

    const input = screen.getByLabelText("New budget");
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

    const input = screen.getByLabelText("New budget");
    await user.clear(input);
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
        },
      }),
    );
    expect(
      screen.getByText("The provider charged more than it quoted, so spending is frozen for this run."),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("New budget")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start a new run" })).toHaveAttribute("href", "/");
  });

  it("a failed run says so and offers a new run", () => {
    renderStep(
      "drafts",
      <DraftsScreen />,
      draftsRun(["APPROVED", "APPROVED", "APPROVED"], { status: "FAILED" }),
    );
    expect(screen.getByRole("heading", { name: "This run failed" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: RENDER_FULL })).toBeDisabled();
  });

  it("before approval it points back to the plan", async () => {
    renderStep("drafts", <DraftsScreen />, makeRun({ forecast: makeForecast(), shots: makeShots() }));
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "Go to the plan" })).toHaveAttribute(
        "href",
        "/runs/run-1/plan",
      ),
    );
    expect(screen.queryByRole("button", { name: RENDER_FULL })).not.toBeInTheDocument();
  });
});
