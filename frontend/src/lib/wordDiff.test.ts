import { describe, expect, it } from "vitest";
import { wordDiff } from "./wordDiff";

const join = (parts: { text: string }[]) => parts.map((part) => part.text).join(" ");
const only = (parts: { text: string; kind: string }[], kind: string) =>
  parts.filter((part) => part.kind === kind).map((part) => part.text);

describe("wordDiff", () => {
  it("marks added words on the new side and removed words on the old side", () => {
    const result = wordDiff("The bottle on a table", "The big bottle on a wooden table");
    expect(only(result.after, "added")).toEqual(["big", "wooden"]);
    expect(only(result.before, "removed")).toEqual([]);
    const swapped = wordDiff("A red cup", "A blue cup");
    expect(only(swapped.before, "removed")).toEqual(["red"]);
    expect(only(swapped.after, "added")).toEqual(["blue"]);
  });

  it("keeps each side's full text", () => {
    const before = "Close-up of a hand, soft light";
    const after = "Close-up of a hand holding the product, soft light";
    const result = wordDiff(before, after);
    expect(join(result.before)).toBe(before);
    expect(join(result.after)).toBe(after);
  });

  it("marks nothing when the prompts match, and copes with empty text", () => {
    const same = wordDiff("one two", "one  two");
    expect(only(same.before, "same")).toEqual(["one", "two"]);
    expect(only(same.after, "added")).toEqual([]);
    expect(wordDiff("", "new words").after.every((part) => part.kind === "added")).toBe(true);
  });
});
