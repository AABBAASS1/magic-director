import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { raiseBudget } from "../api/client";
import type { RunOut, ShotOut, ShotStatus } from "../api/types";
import { RunLayout } from "../layout/Layouts";
import { makeForecast, makeProposal, makeRun, makeShots, makeTally } from "../test/fixtures";
import { renderStep } from "../test/renderStep";
import { FinalScreen } from "./FinalScreen";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  raiseBudget: vi.fn(),
}));

const raiseBudgetMock = vi.mocked(raiseBudget);

const ACTUAL_FORMULA =
  "drafts caught = sum of (re-rolls × (full − draft)) − sum of draft, over drafted shots = 528 − 192 = 336";

const BASELINE_ACTUAL_FORMULA =
  "baseline (actual) = sum of (full-quality cost × review renders) = 288 × 1 + 720 × 2 + 288 × 1 = 2,016";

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
      closed: true,
      baseline_actual: 2016,
      baseline_actual_formula: BASELINE_ACTUAL_FORMULA,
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

    // One credits line on this screen: the money line, so the tally line steps aside.
    expect(screen.queryByRole("complementary", { name: "Credits tally" })).not.toBeInTheDocument();
    expect(screen.getByText(/^Spent/).closest("p")).toHaveTextContent("Spent 1,680 Saved 336");
    await userEvent.setup().click(screen.getByText("Receipt"));
    expect(screen.getByText(ACTUAL_FORMULA)).toBeVisible();
    expect(screen.getByRole("link", { name: "Download MP4" })).toHaveAttribute(
      "href",
      "/api/runs/run-1/video",
    );
    // What each shot cost is in the receipt, not on a screen of its own.
    const costs = screen.getByRole("table", { name: "Credits by shot" });
    expect(within(costs).getAllByRole("row")).toHaveLength(3);
    expect(costs).toBeVisible();
  });

  it("tells the money story in one plain sentence and one checkable subtraction", () => {
    const run = finishedRun();
    run.shots[1] = { ...run.shots[1], draft_attempts: 2 };
    renderStep("final", <FinalScreen />, run);
    const main = document.querySelector(".final__receipt") as HTMLElement;

    expect(within(main).getByText(/Without drafts, every render/)).toHaveTextContent(
      "Without drafts, every render would have been full quality: 2,016 credits. " +
        "1 re-roll was caught at draft price, so this run cost 1,680, 336 less.",
    );
    expect(within(main).getByText(/baseline \(actual\) −/)).toHaveTextContent(
      "2,016 baseline (actual) − 1,680 spent = 336 saved",
    );
    // Actual against forecast in one line (critique F2): both figures from the tally.
    expect(within(main).getByText(/actual vs/)).toHaveTextContent(
      "1,680 actual vs 1,872 forecast: 192 under",
    );
  });

  it("shows spent and saved in one line, and the receipt behind one disclosure", async () => {
    const run = finishedRun();
    renderStep("final", <FinalScreen />, run);

    expect(screen.getByText(/^Spent/).closest("p")).toBeVisible();
    expect(screen.getByText(/baseline \(actual\) −/)).not.toBeVisible();
    expect(screen.getByText(/Without drafts, every render/)).not.toBeVisible();
    expect(screen.getByText("Show the math")).not.toBeVisible();

    await userEvent.setup().click(screen.getByText("Receipt"));
    expect(screen.getByText(/baseline \(actual\) −/)).toBeVisible();
    expect(screen.getByText(/Without drafts, every render/)).toBeVisible();
    expect(screen.getByText(run.tally!.baseline_actual_formula!)).toBeVisible();
  });

  it("has one primary action: Download MP4", () => {
    renderStep("final", <FinalScreen />, finishedRun());
    const primaries = document.querySelectorAll(".button--primary");
    expect(primaries).toHaveLength(1);
    expect(primaries[0]).toHaveAccessibleName("Download MP4");
  });

  describe("the player and the picked shot agree", () => {
    // Real clips run a little over the plan's seconds.
    const starts = [0, 4.04, 8.08];
    const clips = shotsWith("FINAL_READY").map((shot, index) => ({
      ...shot,
      final_url: `/${shot.id}.mp4`,
      starts_at: starts[index],
    }));
    const player = () => screen.getByLabelText<HTMLVideoElement>("Final video");

    it("pressing a shot shows it, past the last frame of the one before", async () => {
      renderStep("final", <FinalScreen />, { ...finishedRun(), shots: clips });
      const second = screen.getByRole("button", { name: "Change shot 2", pressed: false });
      await userEvent.click(second);
      expect(second).toHaveAttribute("aria-pressed", "true");
      expect(screen.getByRole("radio", { name: "Shot 2" })).toBeChecked();
      expect(screen.getByRole("textbox", { name: "Change shot 2" })).toHaveFocus();
      expect(player().currentTime).toBeGreaterThan(4.04);
      expect(player().currentTime).toBeLessThan(4.2);
    });

    it("moving the player picks the shot it lands on", async () => {
      renderStep("final", <FinalScreen />, { ...finishedRun(), shots: clips });
      await userEvent.click(screen.getByRole("radio", { name: "Shot 2" }));
      player().currentTime = 9;
      fireEvent.seeked(player());
      expect(screen.getByRole("radio", { name: "Shot 3" })).toBeChecked();
      player().currentTime = 4.02;
      fireEvent.timeUpdate(player());
      expect(screen.getByRole("radio", { name: "Shot 1" })).toBeChecked();
    });

    it("starts on Auto and leaves it alone while the video plays", () => {
      renderStep("final", <FinalScreen />, { ...finishedRun(), shots: clips });
      player().currentTime = 9;
      fireEvent.timeUpdate(player());
      expect(screen.getByRole("radio", { name: /^Auto/ })).toBeChecked();
    });

    it("opens a new version on what changed", () => {
      renderStep("final", <FinalScreen />, {
        ...finishedRun(),
        shots: clips,
        edit: {
          id: "e", status: "done", request: "r", quote: 72, new_cap: null, message: null,
          shots: [{ shot_id: clips[1].id, number: 2, prompt: "p", picture: null, price: 72 }],
        },
      });
      fireEvent.loadedMetadata(player());
      expect(player().currentTime).toBeGreaterThan(4.04);
    });

    it("leaves a deleted shot out of the canvas and the player", async () => {
      const without = clips.map((shot, index) => ({
        ...shot, removed: index === 1, starts_at: [0, null, 4.04][index],
      }));
      renderStep("final", <FinalScreen />, { ...finishedRun(), shots: without });
      expect(screen.queryByRole("button", { name: "Change shot 2" })).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Change shot 3" }));
      expect(player().currentTime).toBeCloseTo(4.1);
    });

    it("a waiting remake shows its own shot, and no other can be pressed", () => {
      renderStep("final", <FinalScreen />, {
        ...finishedRun(),
        shots: clips,
        edit: {
          id: "e", status: "proposed", request: "r", quote: 72, new_cap: null, message: null,
          shots: [{ shot_id: clips[2].id, number: 3, prompt: "p", picture: null, price: 72 }],
        },
      });
      expect(player().currentTime).toBeGreaterThan(8.08);
      expect(screen.getByRole("button", { name: "Change shot 3" })).toHaveAttribute("aria-pressed", "true");
      expect(screen.getByRole("button", { name: "Change shot 1" })).toBeDisabled();
    });
  });

  it("keeps the video on screen, with one primary action, while a remake waits for its yes", () => {
    renderStep("final", <FinalScreen />, {
      ...finishedRun(),
      edit: {
        id: "edit-1",
        status: "proposed",
        request: "make their hand shake",
        shots: [{ shot_id: "shot-1", number: 2, prompt: "p", picture: null, price: 72 }],
        quote: 72,
        new_cap: null,
        message: null,
      },
    });
    expect(screen.getByLabelText("Final video")).toBeInTheDocument();
    const primaries = document.querySelectorAll(".button--primary");
    expect(primaries).toHaveLength(1);
    expect(primaries[0]).toHaveTextContent("Remake shot 2");
  });

  it("says when the run went over its forecast", () => {
    const run = finishedRun();
    run.tally = { ...run.tally!, spent: 2016, predicted: 1872 };
    renderStep("final", <FinalScreen />, run);
    expect(screen.getByText(/actual vs/)).toHaveTextContent(
      "2,016 actual vs 1,872 forecast: 144 over",
    );
  });

  it("says plainly when drafting cost more than it saved", () => {
    const run = finishedRun();
    run.tally = makeTally({
      spent: 1488,
      saved: -192,
      basis: "actual",
      closed: true,
      baseline_actual: 1296,
      baseline_actual_formula: "f",
    });
    renderStep("final", <FinalScreen />, run);
    expect(screen.getByText(/Without drafts, every render/)).toHaveTextContent(
      "Without drafts, every render would have been full quality: 1,296 credits. " +
        "No draft needed a re-roll, so drafting caught nothing: this run cost 1,488, 192 more.",
    );
  });

  it("a finished run whose video link is missing says what to do", () => {
    const run = { ...finishedRun(), video_url: null };
    renderStep("final", <FinalScreen />, run);
    expect(screen.getByText(/did not send the video's link/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("shows progress while full quality renders", () => {
    const shots = shotsWith("FINAL_READY");
    shots[1] = { ...shots[1], status: "FINALIZING" };
    renderStep(
      "final",
      <FinalScreen />,
      makeRun({
        status: "FINALIZING",
        forecast: makeForecast(),
        shots,
        progress: { percent: 81, done: 2, total: 3, making: "final" },
      }),
    );

    const progress = screen.getByRole("progressbar");
    expect(progress).toHaveAttribute("aria-valuetext", "About 81%");
    expect(screen.getByRole("status")).toHaveTextContent("2 of 3 shots ready");
    // Each shot says where it is; the drafted one is the render in progress.
    const list = screen.getByRole("list", { name: "Shots" });
    expect(within(list).getAllByRole("listitem")[1]).toHaveTextContent(
      "Shot 2: Rendering full quality",
    );
    expect(within(list).getAllByRole("listitem")[0]).toHaveTextContent("Shot 1: Full quality ready");
    expect(screen.queryByLabelText("Final video")).not.toBeInTheDocument();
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

  it("before full quality starts it says so", () => {
    renderStep(
      "final",
      <FinalScreen />,
      makeRun({ status: "DRAFTS_READY", forecast: makeForecast(), shots: shotsWith("DRAFT_READY") }),
    );
    expect(screen.getByText("Full quality starts once every clip is approved.")).toBeInTheDocument();
  });

  it("a pause during full quality can be raised here and continues", async () => {
    const run = makeRun({
      status: "PAUSED_BUDGET",
      budget: 1500,
      forecast: makeForecast(),
      shots: shotsWith("APPROVED"),
      tally: makeTally({ spent: 1440, remaining: 60 }),
      pause: {
        needed: 720,
        reason: "Next render needs 720 credits but only 60 remain.",
        stage: "full_quality",
        to_finish: 720,
        cover_next_budget: 2160,
        cover_rest_budget: 2160,
      },
    });
    raiseBudgetMock.mockResolvedValueOnce({ ...run, status: "FINALIZING", pause: null });
    const user = userEvent.setup();
    const context = renderStep("final", <FinalScreen />, run);

    expect(
      screen.getByRole("region", { name: "Paused at the budget cap during full quality" }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Raise budget to 2,160 and continue" }),
    );
    expect(raiseBudgetMock).toHaveBeenCalledWith("run-1", 2160, true);
    expect(context.refresh).toHaveBeenCalled();
  });

  it("a pause during drafts is named as such and points to Drafts", () => {
    renderStep(
      "final",
      <FinalScreen />,
      makeRun({
        status: "PAUSED_BUDGET",
        budget: 300,
        forecast: makeForecast(),
        shots: shotsWith("PENDING"),
        tally: makeTally({ spent: 288, remaining: 12 }),
        pause: {
          needed: 192,
          reason: "Next render needs 192 credits but only 12 remain in the budget.",
          stage: "drafts",
          to_finish: 1584,
          cover_next_budget: 480,
          cover_rest_budget: 1872,
        },
      }),
    );
    expect(
      screen.getByRole("region", { name: "Paused at the budget cap during drafts" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Full quality has not started/)).toBeInTheDocument();
  });

  it("leads with one number: what was spent, and what that saved", () => {
    renderStep("final", <FinalScreen />, finishedRun());
    const line = screen.getByText(/^Spent/).closest("p")!;
    expect(line).toHaveTextContent("Spent 1,680");
    expect(within(line).getByText("Saved 336")).toBeInTheDocument();
  });

  it("the receipt lists each prompt change with what changed and why", () => {
    const run = finishedRun();
    run.shots[1] = {
      ...run.shots[1],
      history: [
        makeProposal({ id: "c1", status: "applied", feedback: "Make the bottle bigger", reason: "The bottle was small." }),
        makeProposal({ id: "c2", status: "cancelled", feedback: "Add rain" }),
      ],
    };
    renderStep("final", <FinalScreen />, run);
    const receipt = screen.getByRole("region", { name: "What changed" });
    expect(within(receipt).getByText("Shot 2")).toBeInTheDocument();
    expect(within(receipt).getByText("Make the bottle bigger")).toBeInTheDocument();
    expect(within(receipt).getByText("The bottle was small.")).toBeInTheDocument();
    expect(within(receipt).getByText(/The main subject in action, detailed and realistic/)).toBeInTheDocument();
    // A cancelled change changed nothing, so it is not on the receipt.
    expect(within(receipt).queryByText("Add rain")).not.toBeInTheDocument();
  });

  it("says a negative saving plainly in the money line", () => {
    const run = finishedRun();
    run.tally = makeTally({ spent: 1488, saved: -192, basis: "actual", closed: true, baseline_actual: 1296 });
    renderStep("final", <FinalScreen />, run);
    expect(screen.getByText("192 more than without drafts")).toBeInTheDocument();
  });

  it("with no prompt changes there is no receipt section", () => {
    renderStep("final", <FinalScreen />, finishedRun());
    expect(screen.queryByRole("region", { name: "What changed" })).not.toBeInTheDocument();
  });
});
