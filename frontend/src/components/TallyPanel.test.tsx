import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

  it("shows predicted, spent, saved and what is left in the budget", () => {
    render(<TallyPanel tally={makeTally({ spent: 480, remaining: 2020 })} budget={2500} />);

    expect(screen.getByRole("row", { name: /predicted/i })).toHaveTextContent("1,872");
    expect(screen.getByRole("row", { name: /^spent/i })).toHaveTextContent("480");
    expect(screen.getByRole("row", { name: /^saved/i })).toHaveTextContent("72");
    expect(screen.getByRole("row", { name: /left in budget/i })).toHaveTextContent("2,020");
    expect(screen.queryByRole("row", { name: /not yet committed/i })).not.toBeInTheDocument();
  });

  it("names the two 'left' figures so they cannot be confused", () => {
    render(<TallyPanel tally={makeTally({ spent: 480, reserved: 192 })} budget={2500} />);

    // The table figure says what it is; how it is worked out sits one level deeper...
    expect(screen.getByRole("row", { name: /left in budget/i })).not.toHaveTextContent("held");
    expect(screen.getByText("Left in budget = budget − spent − held")).toBeInTheDocument();
    expect(screen.queryByRole("row", { name: /^remaining/i })).not.toBeInTheDocument();
    // ...and the meter's figure, only in its legend, says it also takes the forecast off.
    expect(screen.getByText("Headroom after forecast")).toBeInTheDocument();
    expect(
      screen.getByText("Headroom after forecast: what stays unspent if the forecast holds."),
    ).toBeInTheDocument();
  });

  it("labels each figure with its own basis", () => {
    const { rerender } = render(<TallyPanel tally={makeTally({ spent: 480 })} budget={2500} />);
    // Spent is always real money; Predicted is always the forecast.
    expect(screen.getByRole("row", { name: /^spent/i })).toHaveTextContent("actual");
    expect(screen.getByRole("row", { name: /predicted/i })).toHaveTextContent("estimate");
    expect(screen.getByRole("row", { name: /^saved/i })).toHaveTextContent("estimate");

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
    expect(screen.getByRole("row", { name: /^saved/i })).toHaveTextContent("actual");
    expect(screen.getByRole("row", { name: /^saved/i })).not.toHaveTextContent("estimate");
    expect(screen.getByRole("row", { name: /predicted/i })).toHaveTextContent("estimate");
  });

  it("labels reroll rate as assumption", async () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);
    await userEvent.setup().click(screen.getByText("Show the math"));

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
    const { container } = render(<TallyPanel tally={makeTally()} budget={2500} />);

    // The ring's own percent (forecast of budget) is the only one shown.
    expect(container.querySelector(".tally__budget")).toBeNull();
    expect(screen.queryAllByText(/%/).every((node) => node.closest(".ring"))).toBe(true);
    // The cap already shows the budget; a bare "Budget 2,500" line would only repeat it.
    expect(screen.queryByText(/^Budget/)).not.toBeInTheDocument();
  });

  it("explains the re-roll rate and the baseline in plain words", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);

    expect(screen.getByText(/how often a shot is expected to be rendered again/i)).toBeInTheDocument();
    expect(screen.getByText(/what the run would cost without drafts/i)).toBeInTheDocument();
  });

  it("labels the spill past the cap with its size", () => {
    render(
      <TallyPanel tally={makeTally({ spent: 768, reserved: 0, remaining: 732 })} budget={1500} />,
    );

    expect(screen.getByText("+372")).toBeInTheDocument();
  });

  it("shows the four figures up front and keeps every formula behind Show the math", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);

    expect(screen.getByRole("row", { name: /predicted/i })).toBeVisible();
    expect(screen.getByText("Show the math")).toBeVisible();
    expect(screen.getByText(DRAFTS_CAUGHT_ESTIMATE_FORMULA)).not.toBeVisible();
    expect(screen.getByText(BASELINE_FORMULA)).not.toBeVisible();
    expect(screen.getAllByText("Show the math")).toHaveLength(1);
  });

  it("Show the math reveals the savings and baseline formulas verbatim", async () => {
    const user = userEvent.setup();
    render(<TallyPanel tally={makeTally()} budget={2500} />);

    await user.click(screen.getByText("Show the math"));

    expect(screen.getByText(DRAFTS_CAUGHT_ESTIMATE_FORMULA)).toBeVisible();
    expect(screen.getByText(BASELINE_FORMULA)).toBeVisible();
    expect(screen.getByRole("row", { name: /re-roll rate/i })).toHaveTextContent("0.50");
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
      "Budget meter: 480 spent, 192 reserved, 1,200 forecast still to spend, 628 headroom after forecast, cap 2,500",
    );
  });

  it("splits a forecast over the cap into the part that fits and the part over, never both", () => {
    render(
      <TallyPanel tally={makeTally({ spent: 768, reserved: 0, remaining: 732 })} budget={1500} />,
    );

    expect(screen.getByRole("img", { name: /budget meter/i })).toHaveAccessibleName(
      "Budget meter: 768 spent, 0 reserved, 732 forecast under the cap, 0 headroom after forecast, " +
        "cap 1,500, 372 over the cap",
    );
    // The legend is visual only (aria-hidden); the accessible name above carries the same.
    const legend = screen.getByText(/Forecast over cap/).closest("ul");
    expect(legend).toHaveTextContent("Spent 768");
    expect(legend).toHaveTextContent("Forecast under cap 732");
    expect(legend).toHaveTextContent("Forecast over cap 372");
    expect(legend).not.toHaveTextContent("1,104");
  });

  it("keys a positive saving with the green saved swatch, and only then", () => {
    const { rerender } = render(<TallyPanel tally={makeTally()} budget={2500} />);
    const saved = screen.getByRole("row", { name: /^saved/i });
    expect(saved.querySelector(".swatch--saved")).not.toBeNull();

    rerender(<TallyPanel tally={makeTally({ saved: -192 })} budget={2500} />);
    expect(screen.getByRole("row", { name: /^saved/i }).querySelector(".swatch--saved")).toBeNull();
  });

  it("gives every figure row one leading swatch slot so the labels share a left edge", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);
    for (const name of [/^predicted/i, /^spent/i, /^saved/i, /^left in budget/i]) {
      const row = screen.getByRole("row", { name });
      expect(row.querySelectorAll(".tally__swatch-slot")).toHaveLength(1);
    }
    // Spent wears the ink swatch, as in the meter legend; forecasts and what is left none.
    expect(screen.getByRole("row", { name: /^spent/i }).querySelector(".swatch--spent")).not.toBeNull();
    for (const name of [/^predicted/i, /^left in budget/i]) {
      expect(screen.getByRole("row", { name }).querySelector(".swatch")).toBeNull();
    }
  });

  it("keys only what the strip draws: a zero spent or reserved gets no legend entry", () => {
    render(<TallyPanel tally={makeTally({ spent: 0, reserved: 0 })} budget={2500} />);
    const legend = screen.getByText("Headroom after forecast").closest("ul");

    expect(legend).not.toHaveTextContent("Spent");
    expect(legend).not.toHaveTextContent("Reserved");
    expect(legend).toHaveTextContent("Forecast");
  });

  it("puts the cap label on its own line, apart from the legend", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);
    const cap = screen.getByText(/^Cap 2,500/);
    expect(cap.closest(".meter__legend")).toBeNull();
    expect(cap.closest(".meter__cap-line")).not.toBeNull();
  });

  it("labels spend past the cap honestly in the meter legend", () => {
    render(<TallyPanel tally={makeTally({ spent: 1600, reserved: 0, overrun: 100 })} budget={1500} />);

    expect(screen.getByText("Spent under cap")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /1,500 spent under the cap/ })).toBeInTheDocument();
  });

  it("a finished run shows what is left in the budget, not a forecast still to come", () => {
    render(
      <TallyPanel
        tally={makeTally({ spent: 1488, remaining: 1012, closed: true })}
        budget={2500}
      />,
    );

    expect(screen.getByRole("row", { name: /left in budget/i })).toHaveTextContent("1,012");
    expect(screen.queryByRole("row", { name: /not yet committed/i })).not.toBeInTheDocument();
    expect(screen.getByRole("row", { name: /predicted/i })).toHaveTextContent(
      "forecast at approval",
    );
    expect(screen.getByRole("img", { name: /budget meter/i })).toHaveAccessibleName(
      "Budget meter: 1,488 spent, 0 reserved, 1,012 left in budget, cap 2,500",
    );
    expect(screen.queryByText(/Headroom after forecast/)).not.toBeInTheDocument();
  });

  it("after the run, keeps Saved and the actual baseline formula, not the subtraction", () => {
    const formula =
      "baseline (actual) = sum of (full-quality cost × review renders) = 288 × 1 + 720 × 2 + 288 × 1 = 2,016";
    render(
      <TallyPanel
        tally={makeTally({
          spent: 1680,
          remaining: 820,
          saved: 336,
          basis: "actual",
          closed: true,
          baseline_actual: 2016,
          baseline_actual_formula: formula,
        })}
        budget={2500}
      />,
    );

    // The subtraction lives once, in the main panel's money story (finish review); the
    // rail keeps Saved and the baseline formula it comes from.
    expect(screen.queryByText(/baseline \(actual\) −/)).not.toBeInTheDocument();
    expect(screen.getByRole("row", { name: /^saved/i })).toHaveTextContent("336");
    expect(screen.getByText(formula)).toBeInTheDocument();
    // The forecast's baseline stays as the secondary line, labelled as such.
    expect(screen.getByText(BASELINE_FORMULA)).toBeInTheDocument();
    expect(screen.getByText(/at approval \(estimate\)/i)).toBeInTheDocument();
  });

  it("draws the forecast against the budget as a ring with a text alternative", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);
    expect(
      screen.getByRole("img", {
        name: "Forecast 1,872 credits, 75% of the 2,500 budget, within the budget",
      }),
    ).toBeInTheDocument();
  });

  it("turns the ring's words to over the budget when the forecast passes the cap", () => {
    render(<TallyPanel tally={makeTally()} budget={1500} />);
    expect(screen.getByRole("img", { name: /125% of the 1,500 budget, over the budget/ })).toBeInTheDocument();
  });

  it("a finished run's ring shows what was spent, labelled spent, and says Finished", () => {
    render(
      <TallyPanel
        tally={makeTally({ spent: 1680, remaining: 820, closed: true })}
        budget={2500}
      />,
    );
    expect(
      screen.getByRole("img", {
        name: "Spent 1,680 credits, 67% of the 2,500 budget, within the budget",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("spent", { selector: ".ring__unit" })).toBeInTheDocument();
    expect(screen.getByText("Finished")).toBeInTheDocument();
    expect(screen.queryByText("Within budget")).not.toBeInTheDocument();
  });

  it("labels the ring forecast before anything is spent", () => {
    render(<TallyPanel tally={makeTally()} budget={2500} />);
    expect(screen.getByText("forecast", { selector: ".ring__unit" })).toBeInTheDocument();
    expect(screen.getByText("Within budget")).toBeInTheDocument();
  });
});
