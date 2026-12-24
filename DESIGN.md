---
name: Imagine Engine
description: An AI video run drawn as a light canvas. White nodes on a dot grid, joined by thin grey lines; one orange line leads to the shot that needs a fix.
colors:
  canvas: "#f1f0ea"
  dot: "#d2cfc3"
  wire: "#a8a292"
  node: "#ffffff"
  ink: "#1f1e1a"
  ink-muted: "#615d51"
  hairline: "#dedbd0"
  action: "#1d6648"
  action-hover: "#164f38"
  flag: "#c8430e"
  fill: "#ebe9e1"
  full-quality: "#2a62c4"
  drafts: "#0f7683"
  reserved: "#a37200"
  cap: "#b3261e"
  forecast: "#8b8575"
typography:
  display: { fontFamily: "Hanken Grotesk", fontSize: "clamp(2.25rem, 1.5rem + 2vw, 3.25rem)", fontWeight: 600, letterSpacing: "-0.035em" }
  title2: { fontFamily: "Hanken Grotesk", fontSize: "1.375rem", fontWeight: 600 }
  body: { fontFamily: "Hanken Grotesk", fontSize: "1.0625rem", lineHeight: 1.47 }
  subhead: { fontFamily: "Hanken Grotesk", fontSize: "0.9375rem" }
rounded:
  node: "10px"
  frame: "8px"
  control: "7px"
---

# Imagine Engine: design

The tokens live in `frontend/src/styles/tokens.css`; this file says what they are for.
Why it looks like this: `docs/plans/2026-12-24-canvas-ui.md`.

## The idea

A run is a picture: brief, shots, final video, joined by lines. The clips are the colour.
Everything else is paper, ink and thin grey lines, so the one orange line stands out.

## Nodes and lines

- **Brief** on the left: the subject, what must show, and what to keep out (struck through).
- **A shot that is fine** is a small card. Its line runs straight to the final video.
- **A flagged shot** is large, outlined in orange. An orange line joins it to its fix, and
  a dotted line goes on to the final video, because it is not settled yet.
- **Dashed outlines** are steps that have not happened. **Dotted lines** lead to them.
- Lines are decoration. The order and every status are in the markup.

## Colour

| Token | Only for |
|---|---|
| `action` green | The one primary button on a screen, links, a tick |
| `flag` orange | The shot that needs you: its outline, its line, what is missing |
| `cap` red | Over budget, the hard cap, errors |
| `full-quality`, `drafts`, `reroll`, `reserved`, `forecast` | Credit charts in the folds |

`node frontend/scripts/contrast.mjs` checks the pairs (text 4.5:1, marks 3:1).

## Type

Hanken Grotesk, self-hosted. Weight and size carry the hierarchy. No capitals with wide
tracking, no second display face. Figures that line up use tabular numerals (`.num`).

## Words

- A screen's title says what is going on ("One shot needs a fix"). No subtitle under it.
- A button says the verb and, if it spends, the credits: "Apply fix 192".
- No helper copy under a control. If it needs explaining, change the control.
- Formulas and settings sit in one fold per screen (Details, Receipt).
- `src/test/wordBudget.test.tsx` holds each screen to a word limit.

## Rules

- One `button--primary` per screen. While a shot is flagged, that is its fix.
- No gradients, glass, glows, pills around text, or a card inside a card.
- Radii: node 10, frame 8, control 7.
- Motion: clips loop silently and can be paused, a light sweeps a frame that is rendering.
  With reduced motion, clips wait for a press.
- Targets are at least 40px, 44px where there is room. Focus is always a visible ring.
- 1000px and below: one column, short joining lines, the credits under the steps.
