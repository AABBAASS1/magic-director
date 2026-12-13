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
    // The backend refuses a budget raise once the ledger is frozen, so the copy must
    // not offer one: it says what happened and that a new run is the way on.
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The provider charged 40 credits more than quoted. Spending on this run is frozen " +
        "to protect your budget. Start a new run to keep going.",
    );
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

  it("splits a forecast over the cap into the part that fits and the part over, never both", () => {
    render(
      <TallyPanel tally={makeTally({ spent: 768, reserved: 0, remaining: 732 })} budget={1500} />,
    );

    expect(screen.getByRole("img", { name: /budget meter/i })).toHaveAccessibleName(
      "Budget meter: 768 spent, 0 reserved, 732 forecast under the cap, 0 headroom, " +
        "cap 1,500, 372 over the cap",
    );
    // The legend is visual only (aria-hidden); the accessible name above carries the same.
    const legend = screen.getByText(/Over cap/).closest("ul");
    expect(legend).toHaveTextContent("Spent 768");
    expect(legend).toHaveTextContent("Forecast under cap 732");
    expect(legend).toHaveTextContent("Over cap 372");
    expect(legend).not.toHaveTextContent("1,104");
  });

  it("labels spend past the cap honestly in the meter legend", () => {
    render(<TallyPanel tally={makeTally({ spent: 1600, reserved: 0, overrun: 100 })} budget={1500} />);

    expect(screen.getByText("Spent under cap")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /1,500 spent under the cap/ })).toBeInTheDocument();
  });
});
