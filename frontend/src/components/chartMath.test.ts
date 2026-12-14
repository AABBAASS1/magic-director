import { describe, expect, it } from "vitest";
import {
  budgetPercent,
  ringDescription,
  ringFigure,
  ringVerdict,
  savingsDescription,
  savingsShares,
  shotCostDescription,
  shotCostScale,
} from "./chartMath";

describe("chart arithmetic and text alternatives", () => {
  it("states the forecast as a whole percent of the budget", () => {
    expect(budgetPercent(1872, 2500)).toBe(75);
    expect(budgetPercent(1872, 300)).toBe(624);
    expect(budgetPercent(10, 0)).toBe(100);
    expect(budgetPercent(0, 0)).toBe(0);
  });

  it("describes the ring in words, within or over the budget", () => {
    expect(ringDescription(1872, 2500)).toBe(
      "Forecast 1,872 credits, 75% of the 2,500 budget, within the budget",
    );
    expect(ringDescription(1872, 300)).toBe(
      "Forecast 1,872 credits, 624% of the 300 budget, over the budget",
    );
  });

  it("rings the forecast only before anything is spent, then what was spent", () => {
    expect(ringFigure({ predicted: 1872, spent: 0, closed: false })).toEqual({
      value: 1872,
      label: "forecast",
    });
    expect(ringFigure({ predicted: 1872, spent: 192, closed: false })).toEqual({
      value: 192,
      label: "spent",
    });
    // A closed run's forecast is history: the ring shows the real spend, even zero.
    expect(ringFigure({ predicted: 1872, spent: 0, closed: true })).toEqual({
      value: 0,
      label: "spent",
    });
  });

  it("names the ring's verdict: finished, over or within the budget", () => {
    expect(ringVerdict({ value: 1680, budget: 2500, closed: true })).toBe("Finished");
    expect(ringVerdict({ value: 1872, budget: 300, closed: false })).toBe("Over budget");
    expect(ringVerdict({ value: 1872, budget: 2500, closed: false })).toBe("Within budget");
  });

  it("never says within budget while the rest of the plan cannot fit (paused at the cap)", () => {
    // 288 spent of a 300 budget, but the plan still forecasts 1,872 in all.
    expect(ringVerdict({ value: 288, budget: 300, closed: false, forecast: 1872 })).toBe(
      "Needs more budget",
    );
    expect(ringVerdict({ value: 288, budget: 2500, closed: false, forecast: 1872 })).toBe(
      "Within budget",
    );
  });

  it("describes a spent ring in words", () => {
    expect(ringDescription(1680, 2500, "spent")).toBe(
      "Spent 1,680 credits, 67% of the 2,500 budget, within the budget",
    );
  });

  it("scales the savings bars to the longer of the two", () => {
    expect(savingsShares(2016, 1680)).toEqual({ baseline: 1, spent: 1680 / 2016 });
    expect(savingsShares(1296, 1488)).toEqual({ baseline: 1296 / 1488, spent: 1 });
  });

  it("describes the savings chart for a saving, break-even and a loss", () => {
    expect(savingsDescription(2016, 1680, 336)).toBe(
      "Without drafts 2,016 credits, spent 1,680, 336 saved",
    );
    expect(savingsDescription(1000, 1000, 0)).toBe(
      "Without drafts 1,000 credits, spent 1,000, broke even",
    );
    expect(savingsDescription(1296, 1488, -192)).toBe(
      "Without drafts 1,296 credits, spent 1,488, 192 more than without drafts",
    );
  });

  it("scales shot bars to the costliest shot and names every shot's costs", () => {
    const shots = [
      { index: 0, draft: 0, final: 288 },
      { index: 1, draft: 192, final: 720 },
    ];
    expect(shotCostScale(shots)).toBe(912);
    expect(shotCostDescription(shots)).toBe(
      "Cost per shot: shot 1: no draft, full quality 288; shot 2: draft 192, full quality 720",
    );
  });
});
