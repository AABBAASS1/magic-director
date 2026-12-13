import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  BASELINE_FORMULA,
  DRAFTS_CAUGHT_ACTUAL_FORMULA,
  DRAFTS_CAUGHT_ESTIMATE_FORMULA,
  makeTally,
} from "../test/fixtures";
import { TallyPanel } from "./TallyPanel";

describe("TallyPanel", () => {
  it("renders each savings line with formula verbatim", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);

    expect(screen.getByText("Drafts caught")).toBeInTheDocument();
    expect(screen.getByText(DRAFTS_CAUGHT_ESTIMATE_FORMULA)).toBeInTheDocument();
    expect(screen.getByText(BASELINE_FORMULA)).toBeInTheDocument();
    // Only the lines present in tally.savings are shown.
    expect(screen.queryByText("Prompt check")).not.toBeInTheDocument();
    expect(screen.queryByText("Model choice")).not.toBeInTheDocument();
    expect(screen.queryByText("Dropped shots")).not.toBeInTheDocument();
  });

  it("shows predicted, spent, saved and remaining", () => {
    render(<TallyPanel tally={makeTally({ spent: 480, remaining: 2020 })} budget={2500} />);

    expect(screen.getByRole("row", { name: /predicted/i })).toHaveTextContent("1,872");
    expect(screen.getByRole("row", { name: /spent/i })).toHaveTextContent("480");
    expect(screen.getByRole("row", { name: /^saved/i })).toHaveTextContent("72");
    expect(screen.getByRole("row", { name: /remaining/i })).toHaveTextContent("2,020");
  });

  it("labels values as estimate before the run and actual after", () => {
    const { rerender } = render(<TallyPanel tally={makeTally()} budget={2500} />);
    expect(screen.getAllByText("estimate").length).toBeGreaterThan(0);
    expect(screen.queryByText("actual")).not.toBeInTheDocument();

    const after = makeTally({
      basis: "actual",
      saved: -192,
      savings: [
        {
          source: "drafts_caught",
          credits: -192,
          basis: "actual",
          formula: DRAFTS_CAUGHT_ACTUAL_FORMULA,
          note: null,
        },
      ],
    });
    rerender(<TallyPanel tally={after} budget={2500} />);
    expect(screen.getAllByText("actual").length).toBeGreaterThan(0);
    expect(screen.queryByText("estimate")).not.toBeInTheDocument();
  });

  it("labels reroll rate as assumption", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);

    const row = screen.getByRole("row", { name: /re-roll rate/i });
    expect(row).toHaveTextContent("0.50");
    expect(row).toHaveTextContent("assumption");
  });

  it("shows negative saved with a minus sign", () => {
    const tally = makeTally({
      saved: -240,
      savings: [
        {
          source: "drafts_caught",
          credits: -240,
          basis: "estimate",
          formula: "f",
          note: null,
        },
      ],
    });
    render(<TallyPanel tally={tally} budget={2500} />);

    // U+2212 MINUS SIGN, never the ASCII hyphen.
    expect(screen.getByRole("row", { name: /^saved/i })).toHaveTextContent("−240");
    expect(screen.queryByText(/-240/)).not.toBeInTheDocument();
  });

  it("shows budget as percent of monthly credits", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} monthlyCredits={10000} />);

    expect(screen.getByText(/25%/)).toBeInTheDocument();
  });

  it("hides percent when monthly credits unset", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);

    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
  });

  it("warns about an overrun only when there is one", () => {
    const { rerender } = render(<TallyPanel tally={makeTally()} budget={2500} />);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    rerender(<TallyPanel tally={makeTally({ overrun: 40 })} budget={2500} />);
    expect(screen.getByRole("alert")).toHaveTextContent("40");
  });

  it("describes the budget meter in text", () => {
    render(
      <TallyPanel tally={makeTally({ spent: 480, reserved: 192 })} budget={2500} />,
    );

    const meter = screen.getByRole("img", { name: /budget meter/i });
    expect(meter).toHaveAccessibleName(
      "Budget meter: 480 spent, 192 reserved, 1,200 forecast still to spend, 628 headroom, cap 2,500",
    );
  });
});
