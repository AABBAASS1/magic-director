import { describe, expect, it } from "vitest";
import { wirePath } from "./wire";

const box = (left: number, top: number, width = 100, height = 50) => ({ left, top, width, height });

describe("wirePath", () => {
  it("runs from the right edge of one node to the left edge of the next, at mid height", () => {
    expect(wirePath(box(0, 0), box(300, 200))).toBe("M100 25C200 25 200 225 300 225");
  });

  it("is a straight line between nodes at the same height", () => {
    expect(wirePath(box(0, 0), box(300, 0))).toBe("M100 25C200 25 200 25 300 25");
  });

  it("draws nothing when the next node is not to the right (stacked on a phone)", () => {
    expect(wirePath(box(0, 0), box(0, 200))).toBeNull();
  });

  it("draws nothing for a node with no size (not laid out yet)", () => {
    expect(wirePath(box(0, 0), box(300, 0, 0, 0))).toBeNull();
  });
});
