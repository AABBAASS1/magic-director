import { describe, expect, it } from "vitest";
import { makeTally } from "../test/fixtures";
import { meterSegments, shareOfBudget } from "./budgetMeter";

/** The drawn parts plus what spills past the cap must always account for every credit. */
function drawnTotal(s: ReturnType<typeof meterSegments>): number {
  return s.spent + s.reserved + s.forecastLeft + s.headroom;
}

describe("meterSegments", () => {
  it("fits a fresh plan under its budget with headroom left", () => {
    const s = meterSegments(makeTally({ predicted: 1872 }), 2500);

    expect(s).toEqual({ spent: 0, reserved: 0, forecastLeft: 1872, headroom: 628, overCap: 0 });
  });

  it("clamps in order spent, reserved, forecast, so only the forecast past the cap spills", () => {
    const s = meterSegments(makeTally({ spent: 768, reserved: 0, predicted: 1872 }), 1500);

    expect(s).toEqual({ spent: 768, reserved: 0, forecastLeft: 732, headroom: 0, overCap: 372 });
    expect(drawnTotal(s)).toBe(1500);
  });

  it("puts real spend past the cap into overCap when the provider overran", () => {
    // Spent 1,600 of a 1,500 budget, 100 reserved, forecast 1,872.
    const s = meterSegments(makeTally({ spent: 1600, reserved: 100, predicted: 1872 }), 1500);

    expect(s).toEqual({ spent: 1500, reserved: 0, forecastLeft: 0, headroom: 0, overCap: 372 });
    expect(drawnTotal(s)).toBe(1500);
  });

  it("handles a budget of 0 without dividing by zero", () => {
    const s = meterSegments(makeTally({ spent: 0, predicted: 1872 }), 0);

    expect(s).toEqual({ spent: 0, reserved: 0, forecastLeft: 0, headroom: 0, overCap: 1872 });
  });
});

describe("meterSegments on a closed run", () => {
  it("draws no forecast still to spend once the run is finished", () => {
    // Spent 1,488 of a 1,872 forecast; the other 384 will never be spent.
    const s = meterSegments(makeTally({ spent: 1488, closed: true }), 2500);

    expect(s).toEqual({ spent: 1488, reserved: 0, forecastLeft: 0, headroom: 1012, overCap: 0 });
  });
});

describe("shareOfBudget", () => {
  it("is a plain percentage of the budget", () => {
    expect(shareOfBudget(1872, 2500)).toBe("74.88%");
    expect(shareOfBudget(732, 1500)).toBe("48.8%");
  });

  it("returns 0% for a budget of 0 instead of dividing by zero", () => {
    expect(shareOfBudget(500, 0)).toBe("0%");
    expect(shareOfBudget(0, 0)).toBe("0%");
  });
});
