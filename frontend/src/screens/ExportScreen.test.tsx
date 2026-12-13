import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { makeForecast, makeRun, makeShots, makeTally } from "../test/fixtures";
import { renderStep } from "../test/renderStep";
import { ExportScreen } from "./ExportScreen";

describe("ExportScreen", () => {
  it("offers only Download MP4, with the file name and a one-line receipt", () => {
    renderStep(
      "export",
      <ExportScreen />,
      makeRun({
        id: "3f2a9c41-7d0e-4b8a-9c11-000000000000",
        status: "FINAL_READY",
        forecast: makeForecast(),
        shots: makeShots(),
        video_url: "/api/runs/3f2a9c41-7d0e-4b8a-9c11-000000000000/video",
        tally: makeTally({ spent: 1680, remaining: 820, saved: 336, basis: "actual" }),
      }),
    );

    const download = screen.getByRole("link", { name: "Download MP4" });
    expect(download).toHaveAttribute(
      "href",
      "/api/runs/3f2a9c41-7d0e-4b8a-9c11-000000000000/video",
    );
    expect(download).toHaveAttribute("download", "imagine-engine-3f2a9c41.mp4");
    expect(screen.getByText("imagine-engine-3f2a9c41.mp4")).toBeInTheDocument();
    expect(screen.getByText(/^Spent/)).toHaveTextContent(
      "Spent 1,680 of 1,872 predicted credits. Saved 336 (actual).",
    );
    // Phase 1 has one export; no disabled placeholders for the others.
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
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
});
