import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { makeBrief, makeCheck } from "../test/fixtures";
import { OnBriefChips } from "./OnBriefChips";

describe("OnBriefChips", () => {
  it("a flagged shot says what is missing", () => {
    render(<OnBriefChips check={makeCheck()} covers={["m1", "m2"]} brief={makeBrief()} />);

    expect(screen.getByText("The glowing seed")).toBeInTheDocument();
    expect(screen.getByText("The lighthouse at night missing")).toBeInTheDocument();
    // The state is in words for a screen reader, not only in the icon.
    expect(screen.getByRole("list", { name: "On-brief check" })).toBeInTheDocument();
    expect(screen.getByText("Seen:")).toBeInTheDocument();
    expect(screen.getByText("Missing:")).toBeInTheDocument();
  });

  it("says Not checked quietly when there is no verdict", () => {
    render(<OnBriefChips check={null} covers={["m1"]} brief={makeBrief()} />);
    expect(screen.getByText("Not checked")).toBeInTheDocument();
  });

  it("names an avoid item that showed up", () => {
    const check = makeCheck({
      items: [],
      avoid_seen: [{ id: "a1", state: "seen", note: "A caption appears" }],
    });
    render(<OnBriefChips check={check} covers={[]} brief={makeBrief()} />);
    expect(screen.getByText("Any text on screen showed up")).toBeInTheDocument();
  });

  it("shows only the items this shot covers", () => {
    render(<OnBriefChips check={makeCheck()} covers={["m1"]} brief={makeBrief()} />);
    expect(screen.queryByText(/lighthouse/)).not.toBeInTheDocument();
  });
});
