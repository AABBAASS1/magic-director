import { describe, expect, it } from "vitest";
import {
  budgetPercent,
  ringDescription,
  savingsDescription,
  savingsShares,
  shotCostDescription,
  shotCostScale,
} from "./charts";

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
