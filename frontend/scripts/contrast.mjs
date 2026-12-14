// WCAG 2.x contrast for every token pair the dusk mist look uses.
// Usage: node scripts/contrast.mjs   (exit 1 if any pair misses its target)
// Grounds are modelled, not guessed: the sky (styles/tokens.css canvas + layout/Ambient.css),
// the brightest spot it can reach behind a card, the backdrop darkening of the glass, then the glass itself.
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const over = (fg, a, bg) => fg.map((c, i) => c * a + bg[i] * (1 - a));
const lin = (c) => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
const ratio = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

// The backdrop-filter brightness factor in tokens.css (--blur-glass).
const BRIGHTNESS = 0.55;
const white = [255, 255, 255];
const sky = {
  canvas: hex("#0d0b1a"),
  // Brightest case for the glass: bottom of the sky, horizon glow at its peak and a cloud over it.
  worst: over([255, 170, 150], 0.1, over([255, 150, 110], 0.3, hex("#2c1a54"))),
  // Typical case: indigo light high in the sky.
  indigo: over([70, 58, 190], 0.7, hex("#151033")),
};
const glassOn = (ground, alpha) => over(white, alpha, ground.map((c) => c * BRIGHTNESS));
const surfaces = {
  "card on canvas": glassOn(sky.canvas, 0.07),
  "card on indigo sky": glassOn(sky.indigo, 0.07),
  "card on horizon (worst)": glassOn(sky.worst, 0.07),
  "raised glass on horizon (worst)": glassOn(sky.worst, 0.12),
};

const text = {
  "ink #f4f2ff": "#f4f2ff",
  "ink-muted #bdb8dc": "#bdb8dc",
  "ink-faint #bab4da": "#bab4da",
  "link (violet) #c9bfff": "#c9bfff",
  "full-quality text #a4d0ff": "#a4d0ff",
  "drafts text #86e4f1": "#86e4f1",
  "re-roll text #efc2fc": "#efc2fc",
  "saved text #6eeaa0": "#6eeaa0",
  "cap text #ffaaa4": "#ffaaa4",
};
const fills = {
  "full-quality #4da3ff": "#4da3ff",
  "drafts #3cc8de": "#3cc8de",
  "re-roll #d98bf5": "#d98bf5",
  "saved #4ade80": "#4ade80",
  "reserved #ffd24a": "#ffd24a",
  "cap #ff6159": "#ff6159",
  "forecast #a6a1cc": "#a6a1cc",
  "spent #cfc9f5": "#cfc9f5",
  "focus ring #c9bfff": "#c9bfff",
};

let failed = 0;
const rows = [];
const check = (kind, name, fg, surfaceName, bg, min) => {
  const r = ratio(fg, bg);
  const ok = r >= min;
  if (!ok) failed++;
  rows.push(`${ok ? "PASS" : "FAIL"}  ${r.toFixed(2).padStart(5)}:1  (min ${min})  ${kind.padEnd(5)} ${name}  on  ${surfaceName}`);
};
for (const [sn, bg] of Object.entries(surfaces)) {
  for (const [n, h] of Object.entries(text)) check("text", n, hex(h), sn, bg, 4.5);
  for (const [n, h] of Object.entries(fills)) check("fill", n, hex(h), sn, bg, 3);
}
// Tinted pills: the hue text sits on its own 15% tint over the worst card.
const tint = (h, a) => over(hex(h), a, surfaces["card on horizon (worst)"]);
check("text", "full-quality text on its tint", hex("#a4d0ff"), "blue tint 16%", tint("#4da3ff", 0.16), 4.5);
check("text", "drafts text on its tint", hex("#86e4f1"), "teal tint 16%", tint("#3cc8de", 0.16), 4.5);
check("text", "re-roll text on its tint", hex("#efc2fc"), "re-roll tint 16%", tint("#d98bf5", 0.16), 4.5);
check("text", "saved text on its tint", hex("#6eeaa0"), "green tint 15%", tint("#4ade80", 0.15), 4.5);
check("text", "cap text on its tint", hex("#ffaaa4"), "red tint 16%", tint("#ff6159", 0.16), 4.5);
check("text", "link on action tint", hex("#c9bfff"), "violet tint 16%", tint("#8b73ff", 0.16), 4.5);
// Primary: white on both ends of the violet gradient.
check("text", "white on primary top #7157ec", white, "primary gradient", hex("#7157ec"), 4.5);
check("text", "white on primary bottom #5233d4", white, "primary gradient", hex("#5233d4"), 4.5);
check("text", "white on primary hover top #7459ee", white, "primary hover", hex("#7459ee"), 4.5);
check("text", "white on primary hover bottom #5a3adb", white, "primary hover", hex("#5a3adb"), 4.5);
// The cap marker and focus ring against the page itself.
check("fill", "cap marker #ff6159", hex("#ff6159"), "canvas", sky.canvas, 3);
check("fill", "violet focus ring", hex("#c9bfff"), "canvas", sky.canvas, 3);

console.log(rows.join("\n"));
console.log(`\n${rows.length - failed}/${rows.length} pairs pass`);
process.exit(failed ? 1 : 0);
