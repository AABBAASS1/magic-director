// WCAG 2.x contrast for the canvas palette, read straight from styles/tokens.css.
// Usage: node scripts/contrast.mjs   (exit 1 if any pair misses its target)
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../src/styles/tokens.css", import.meta.url), "utf8");
const token = (name) => {
  const hex = css.match(new RegExp(`--color-${name}:\\s*(#[0-9a-f]{6})`, "i"))?.[1];
  if (!hex) throw new Error(`No hex value for --color-${name} in tokens.css`);
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
};
const lin = (c) => ((c /= 255) <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
const ratio = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

/** [min, what is drawn, what it is drawn on] */
const pairs = [];
const each = (min, fronts, grounds) => {
  for (const front of fronts) for (const ground of grounds) pairs.push([min, front, ground]);
};
// Text: 4.5:1 on the board and on a node; the plain inks on a quiet button too.
each(4.5, ["ink", "ink-muted", "action", "flag", "cap-text", "saved", "full-quality", "drafts"], ["node"]);
each(4.5, ["ink", "ink-muted", "action", "cap-text", "saved"], ["canvas"]);
each(4.5, ["ink", "ink-muted"], ["fill", "fill-strong"]);
each(4.5, ["cap-text"], ["cap-tint"]);
each(4.5, ["on-fill"], ["action", "action-hover"]);
// Marks that carry meaning: 3:1. The grey lines between nodes are decoration (the order is
// in the markup), so they are not held to it.
each(3, ["flag", "focus"], ["canvas", "node"]);
each(3, ["full-quality", "drafts", "reroll", "saved", "reserved", "cap", "forecast"], ["node"]);

let failed = 0;
for (const [min, front, ground] of pairs) {
  const r = ratio(token(front), token(ground));
  if (r < min) failed++;
  console.log(`${r < min ? "FAIL" : "PASS"}  ${r.toFixed(2).padStart(5)}:1  (min ${min})  ${front} on ${ground}`);
}
console.log(`\n${pairs.length - failed}/${pairs.length} pairs pass`);
process.exit(failed ? 1 : 0);
