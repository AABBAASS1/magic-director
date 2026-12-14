// macOS file names ignore case, Linux's don't. If `charts.ts` and `Charts.tsx`
// both exist, `import "./Charts"` loads a different file on a Mac than in CI,
// and the page goes blank there. This guard fails on any such pair.
import { describe, expect, it } from "vitest";

// Vite lists the files at build time; nothing is imported (no `eager`).
const files = Object.keys(import.meta.glob("./**/*.{ts,tsx,js,jsx}"));

describe("source file names", () => {
  it("never differ only by letter case (would break imports on macOS)", () => {
    const byKey = new Map<string, string[]>();
    for (const file of files) {
      const key = file.replace(/\.(ts|tsx|js|jsx)$/, "").toLowerCase();
      byKey.set(key, [...(byKey.get(key) ?? []), file]);
    }
    const clashes = [...byKey.values()].filter((group) => group.length > 1);
    expect(files.length).toBeGreaterThan(20);
    expect(clashes).toEqual([]);
  });
});
