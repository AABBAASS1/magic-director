import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { raiseBudget } from "../api/client";
import type { RunOut, ShotOut, ShotStatus } from "../api/types";
import { RunLayout } from "../layout/Layouts";
import { makeForecast, makeRun, makeShots, makeTally } from "../test/fixtures";
import { renderStep } from "../test/renderStep";
import { FinalScreen } from "./FinalScreen";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  raiseBudget: vi.fn(),
}));

const raiseBudgetMock = vi.mocked(raiseBudget);

const ACTUAL_FORMULA =
  "drafts caught = Σ re-rolls × (full − draft) − Σ draft, over drafted shots = 528 − 192 = 336";

function shotsWith(status: ShotStatus): ShotOut[] {
  return makeShots().map((shot) => ({ ...shot, status }));
}

/** The demo run after regenerating shot 2 once: spent 1,680, saved 336 actual. */
function finishedRun(): RunOut {
  return makeRun({
    status: "FINAL_READY",
    forecast: makeForecast(),
    shots: shotsWith("FINAL_READY"),
    video_url: "/api/runs/run-1/video",
    tally: makeTally({
      spent: 1680,
      remaining: 820,
      saved: 336,
      basis: "actual",
      savings: [
        {
          source: "drafts_caught",
          credits: 336,
          basis: "actual",
          formula: ACTUAL_FORMULA,
          note: null,
        },
      ],
    }),
  });
}

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

describe("FinalScreen", () => {
  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it("final shows actual saved", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(finishedRun())));
    render(
      <MemoryRouter initialEntries={["/runs/run-1/final"]}>
        <Routes>
          <Route path="/runs/:id" element={<RunLayout />}>
            <Route path="final" element={<FinalScreen />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    const video = await screen.findByLabelText("Final video");
    expect(video).toHaveAttribute("src", "/api/runs/run-1/video");
    expect(video).toHaveAttribute("controls");

    const tally = screen.getByRole("complementary", { name: "Credits tally" });
    const saved = within(tally).getByRole("row", { name: /^Saved/ });
    expect(saved).toHaveTextContent("actual");
    expect(saved).toHaveTextContent("336");
    expect(within(tally).getByText(ACTUAL_FORMULA)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continue to export" })).toHaveAttribute(
      "href",
      "/runs/run-1/export",
    );
  });

  it("shows progress while full quality renders", () => {
    const shots = shotsWith("FINAL_READY");
    shots[1] = { ...shots[1], status: "FINALIZING" };
    renderStep(
      "final",
      <FinalScreen />,
      makeRun({ status: "FINALIZING", forecast: makeForecast(), shots }),
    );

    const progress = screen.getByRole("progressbar", { name: "Full-quality shots ready" });
    expect(progress).toHaveAttribute("value", "2");
    expect(progress).toHaveAttribute("max", "3");
    expect(screen.getByText("2 of 3 shots ready at full quality")).toBeInTheDocument();
    expect(screen.queryByLabelText("Final video")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Continue to export" })).not.toBeInTheDocument();
  });

  it("a failed run says so and links back to Drafts", () => {
    renderStep(
      "final",
      <FinalScreen />,
      makeRun({ status: "FAILED", forecast: makeForecast(), shots: shotsWith("APPROVED") }),
    );
    expect(screen.getByRole("heading", { name: "The final video was not made" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Drafts" })).toHaveAttribute(
      "href",
      "/runs/run-1/drafts",
    );
  });

  it("before full quality starts it points to Drafts", () => {
    renderStep(
      "final",
      <FinalScreen />,
      makeRun({ status: "DRAFTS_READY", forecast: makeForecast(), shots: shotsWith("DRAFT_READY") }),
    );
    expect(screen.getByRole("link", { name: "Go to Drafts" })).toHaveAttribute(
      "href",
      "/runs/run-1/drafts",
    );
  });

  it("a pause during full quality can be raised here and continues", async () => {
    const run = makeRun({
      status: "PAUSED_BUDGET",
      budget: 1500,
      forecast: makeForecast(),
      shots: shotsWith("APPROVED"),
      tally: makeTally({ spent: 1440, remaining: 60 }),
      pause: { needed: 720, reason: "Next render needs 720 credits but only 60 remain." },
    });
    raiseBudgetMock.mockResolvedValueOnce({ ...run, status: "FINALIZING", pause: null });
    const user = userEvent.setup();
    const context = renderStep("final", <FinalScreen />, run);

    await user.click(
      screen.getByRole("button", { name: "Raise budget to 2,160 and continue" }),
    );
    expect(raiseBudgetMock).toHaveBeenCalledWith("run-1", 2160, true);
    expect(context.refresh).toHaveBeenCalled();
  });
});
