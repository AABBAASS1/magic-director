import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { RunOut } from "../api/types";
import { makeForecast, makeRun, makeShots, makeTally } from "../test/fixtures";
import { renderStep } from "../test/renderStep";
import { ExportScreen } from "./ExportScreen";

const RUN_ID = "3f2a9c41-7d0e-4b8a-9c11-000000000000";

/** The demo run after regenerating shot 2 once: spent 1,680, saved 336 actual. */
function finishedRun(): RunOut {
  const shots = makeShots().map((shot) => ({ ...shot, status: "FINAL_READY" as const }));
  shots[0] = { ...shots[0], draft_attempts: 1, spent: 288, spent_formula: "1 × 288 = 288" };
  shots[1] = {
    ...shots[1],
    draft_attempts: 2,
    spent: 192 * 2 + 720,
    spent_formula: "2 × 192 + 1 × 720 = 1,104",
  };
  shots[2] = { ...shots[2], draft_attempts: 1, spent: 288, spent_formula: "1 × 288 = 288" };
  return makeRun({
    id: RUN_ID,
    status: "FINAL_READY",
    forecast: makeForecast(),
    shots,
    video_url: `/api/runs/${RUN_ID}/video`,
    tally: makeTally({
      spent: 1680,
      remaining: 820,
      saved: 336,
      basis: "actual",
      closed: true,
      baseline_actual: 2016,
      baseline_actual_formula: "f",
    }),
  });
}

describe("ExportScreen", () => {
  it("offers Download MP4 again, with the file name", () => {
    renderStep("export", <ExportScreen />, finishedRun());

    const download = screen.getByRole("link", { name: "Download MP4" });
    expect(download).toHaveAttribute("href", `/api/runs/${RUN_ID}/video`);
    expect(download).toHaveAttribute("download", "imagine-engine-3f2a9c41.mp4");
    expect(screen.getByText("imagine-engine-3f2a9c41.mp4")).toBeInTheDocument();
    // Phase 1 has one export; no disabled placeholders for the others.
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("itemises the run: per-shot spend, draft decisions, actual against forecast", () => {
    renderStep("export", <ExportScreen />, finishedRun());
    const receipt = screen.getByRole("table", { name: "Credits by shot" });
    const rows = within(receipt).getAllByRole("row");

    expect(rows[1]).toHaveTextContent("Shot 1Full quality, draft skipped1 full-quality render288");
    expect(rows[2]).toHaveTextContent("Shot 2Draft first2 drafts, 1 full-quality render1,104");
    expect(rows[3]).toHaveTextContent("Shot 3Full quality, draft skipped1 full-quality render288");
    expect(within(receipt).getByRole("row", { name: /Spent/ })).toHaveTextContent("1,680");
    expect(screen.getByText(/actual vs/)).toHaveTextContent(
      "1,680 actual vs 1,872 forecast: 192 under",
    );
    expect(screen.getByText(/baseline \(actual\) −/)).toHaveTextContent(
      "2,016 baseline (actual) − 1,680 spent = 336 saved",
    );
  });

  it("keeps each shot's charge formula behind Show the math, verbatim", async () => {
    renderStep("export", <ExportScreen />, finishedRun());
    // Unit prices from the backend's real charges (critique F24).
    const formula = screen.getByText("2 × 192 + 1 × 720 = 1,104");
    expect(formula).not.toBeVisible();

    await userEvent.setup().click(screen.getByText("Show the math"));
    expect(formula).toBeVisible();
    expect(formula.closest("li")).toHaveTextContent(/^Shot 2/);
  });

  it("ends with a way to start a new run", () => {
    renderStep("export", <ExportScreen />, finishedRun());
    expect(screen.getByRole("link", { name: "Start a new run" })).toHaveAttribute("href", "/");
  });

  it("before the final video exists it says so and links to where the run is", () => {
    renderStep(
      "export",
      <ExportScreen />,
      makeRun({ status: "FINALIZING", forecast: makeForecast(), shots: makeShots() }),
    );
    expect(screen.queryByRole("link", { name: "Download MP4" })).not.toBeInTheDocument();
    expect(screen.getByText(/not ready yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Final" })).toHaveAttribute(
      "href",
      "/runs/run-1/final",
    );
  });

  it("draws without drafts against spent beside the download, with a text alternative", () => {
    renderStep("export", <ExportScreen />, finishedRun());
    expect(
      screen.getByRole("img", { name: "Without drafts 2,016 credits, spent 1,680, 336 saved" }),
    ).toBeInTheDocument();
  });
});
