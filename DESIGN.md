---
name: Imagine Engine
description: A credit-smart AI video agent whose run screen draws every credit as a measured colour bar against a hard cap.
colors:
  ground: "#f1f1ee"
  panel: "#ffffff"
  rule: "#d5d5d0"
  ink: "#121212"
  ink-muted: "#55554f"
  on-ink: "#ffffff"
  on-ink-muted: "#b9b9b3"
  on-ink-unavailable: "#85857f"
  reserved-yellow: "#e3c800"
  drafts-cyan: "#00a9ba"
  saved-green: "#2e9e4c"
  reroll-magenta: "#b8168f"
  full-quality-blue: "#1f4fd1"
  primary-hover: "#1a43b3"
  primary-active: "#163a9b"
  cap-red: "#d62828"
  cap-text: "#b01f1f"
  cap-tint: "#fbeaea"
  forecast-grey: "#bfbfbf"
  field-border: "#8a8a84"
typography:
  display:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  figure:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  body:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.2
  caption:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.35
  formula:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.35
    fontFeature: "tnum"
rounded:
  radius: "2px"
spacing:
  space-4: "4px"
  space-8: "8px"
  space-12: "12px"
  space-16: "16px"
  space-24: "24px"
  space-32: "32px"
  space-48: "48px"
components:
  button-primary:
    backgroundColor: "{colors.full-quality-blue}"
    textColor: "{colors.on-ink}"
    typography: "{typography.label}"
    rounded: "{rounded.radius}"
    padding: "0 16px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-primary-active:
    backgroundColor: "{colors.primary-active}"
  button-secondary:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.radius}"
    padding: "0 16px"
    height: "44px"
  button-secondary-hover:
    backgroundColor: "{colors.ground}"
  button-disabled:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink-muted}"
  button-small:
    padding: "0 12px"
    height: "36px"
  input:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.radius}"
    padding: "8px 12px"
    height: "44px"
  topbar:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.on-ink}"
    height: "56px"
    padding: "0 24px"
  demo-chip:
    textColor: "{colors.on-ink}"
    typography: "{typography.caption}"
    rounded: "{rounded.radius}"
    padding: "4px 8px"
  work-panel:
    backgroundColor: "{colors.panel}"
    rounded: "{rounded.radius}"
    padding: "32px"
  tally-panel:
    backgroundColor: "{colors.panel}"
    rounded: "{rounded.radius}"
    padding: "24px"
    width: "360px"
  budget-meter:
    backgroundColor: "{colors.panel}"
    height: "28px"
  cap-message:
    backgroundColor: "{colors.cap-tint}"
    textColor: "{colors.ink}"
    rounded: "{rounded.radius}"
    padding: "12px"
---

# Design System: Imagine Engine

## Overview

**Creative North Star: "The Broadcast Test Card"**

The run screen is an instrument, and money is what it measures. The world is a broadcast colour-bar test card: a light neutral ground, white work panels held by hairline rules, a near-black bar across the top, and a fixed set of saturated bar hues that each mean exactly one thing about credits. Nothing is decorative. A hue appears only as a fill (a meter segment, a 10px key, a render-progress bar) with ink words beside it, so colour is a key to the numbers, never a mood.

The signature is the budget meter: a single strip whose full width is the budget, filled left to right with spent (ink), reserved (yellow), forecast still to spend (75% grey) and headroom (white), closed by a red 2px hard-cap edge labelled with the budget. A forecast over budget spills past that edge in red and writes its size. Everything else in the system is quieter than the meter: tables with plain rules, tabular figures, formulas set small and verbatim under the numbers they produce.

The system refuses the category default: a grey SaaS card grid with one blue accent, big hero numbers, soft shadows and rounded cards. Panels are flat and ruled, corners are 2px, and the biggest type on any screen is a 28px screen title.

**Key Characteristics:**
- Light ground, white ruled panels, black top bar: three surfaces, no shadows.
- Seven bar hues, one meaning each, shown only as fills keyed by ink words.
- Every credit figure in tabular numerals, with its basis (estimate or actual) and its formula beside it.
- One typeface, Archivo, at six sizes; weight carries hierarchy, not scale.
- A sticky 360px tally rail on every screen, led by the budget meter.

## Colors

A near-neutral ground and ink carry the page; seven test-card hues are reserved for credit meanings and never used as decoration.

### Primary
- **Full-Quality Blue** (#1f4fd1): Full-quality renders, the primary action button, the keyboard focus ring and the text caret. Hover deepens to **Primary Hover** (#1a43b3), press to **Primary Active** (#163a9b).

### Meaning Hues (the colour bars)
- **Reserved Yellow** (#e3c800): Credits held for work in flight, in the meter and its legend. Also the text-selection highlight.
- **Drafts Cyan** (#00a9ba): Draft renders: the draft-first decision key, the draft render-progress bar.
- **Saved Green** (#2e9e4c): Saved credits; the key appears in the tally only when savings are above zero.
- **Re-roll Magenta** (#b8168f): The re-roll assumption and regenerate actions.
- **Cap Red** (#d62828): The hard cap edge, overrun spill, error borders and the 2px rule over a paused or failed notice. For red text use **Cap Text** (#b01f1f, 6.9:1 on white); for a filled message ground use **Cap Tint** (#fbeaea).
- **Forecast Grey** (#bfbfbf): Forecast credits not yet spent, in the meter only.

### Neutral
- **Ground** (#f1f1ee): Page background, hover fill for secondary buttons, disabled control fill, suggestion wells.
- **Panel White** (#ffffff): Work panel, tally panel, fields, headroom in the meter.
- **Rule** (#d5d5d0): Every 1px panel border and table rule.
- **Ink** (#121212): Text, the top bar, spent credits, secondary button borders, the heavy 1px rule that opens a decision band, the switched-off 9:16 video frame.
- **Ink Muted** (#55554f): Secondary text, hints, formulas, table headers (7:1 on white).
- **Field Border** (#8a8a84): Resting edge of inputs, selects and textareas (3.5:1 on white).
- **On-Ink** (#ffffff), **On-Ink Muted** (#b9b9b3), **On-Ink Unavailable** (#85857f): Text on the black bar: current step, other steps and the demo chip outline, steps not reachable yet.

### Named Rules
**The One Hue, One Meaning Rule.** Each colour-bar hue owns a single credit meaning and appears only where that meaning is shown. Blue is the one shared hue: full quality and the primary action are the same decision. If a new state needs a colour, it gets words, not a hue already taken.

**The Fill Not Text Rule.** Bar hues are fills with ink labels (meter segments, 10px swatches with a 1px ink outline, progress bars). The only coloured text is Cap Text red for errors and the cap label.

**The Demo Is Words Rule.** Demo mode is an outlined chip on the black bar (1px On-Ink Muted outline, no fill) reading "Demo: nothing is charged" ("Demo" on narrow screens, full sentence kept for screen readers). Yellow cannot mark demo mode because yellow means reserved credits.

## Typography

**Sans Font:** Archivo (self-hosted variable woff2, weights 400 to 700, latin and latin-ext subsets), falling back to system-ui. A sturdy grotesque with broadcast-caption plainness; one family for every role.

### Hierarchy
- **Display** (700, 28px, 1.2, -0.02em): Screen titles only ("Plan and cost", "Drafts").
- **Headline** (700, 20px, 1.2, -0.01em): Section titles, the Tally title, pause and failure titles.
- **Figure** (600, 20px, tabular, -0.01em): The tally's headline credit figures; quiet figure tables drop to 16px.
- **Body** (400, 16px, 1.5): Running text, field values, the idea textarea.
- **Label** (600, 14px, 1.2): Buttons, field labels, step tabs (500, current step 700), tables set at 14px with 1.35 leading.
- **Caption** (600, 12px, 1.35): Table headers, basis tags ("estimate", "actual"), shot status, the demo chip, meter legend.
- **Formula** (400 to 500, 12px, 1.35, tabular, Ink Muted): Backend formulas, verbatim, under the figure they produce.

### Named Rules
**The Tabular Rule.** Every credit number is set in tabular figures (`.num`, every `table`, every `.input`), so columns of credits line up by digit.

**The Subset Rule.** Only characters inside the self-hosted Archivo subset are used. Words replace the summation, approximately and arrow signs ("sum of", "about", "to"); the minus sign (U+2212) and multiplication sign are covered and stay.

## Layout

A two-column workspace, max 1280px, centred with 24px gutters: the work panel (fluid, 32px padding) left and the tally rail (360px) right, 24px apart, top-aligned. The rail is sticky at top-bar height plus 24px. The top bar spans the full width with its content on the same 1280px measure, so the product name lines up with the work panel.

Spacing runs on a 4px-based scale (4, 8, 12, 16, 24, 32, 48). Screens stack with 24px between bands (Plan uses 32px); inside a band 8 to 16px. Prose keeps a 60 to 68ch measure even inside the wide Plan screen.

Breakpoints, observed: at 1100px the Plan settings fields go from three columns to two; at 1080px the Drafts contact sheet goes from three 9:16 frames across to one per row; at 900px the workspace becomes one column with 16px gutters, the rail stops sticking, and the tally precedes the work on every screen except Idea, where the textarea and "Plan it" lead and the empty tally follows; at 720px the top bar wraps to two fixed rows (80px total: name and chip, then the scrolling step tabs) and the shots table becomes labelled blocks; at 560px fields and pause controls go full width and recent runs stack.

Narrow screens keep the paid decision in reach: the Drafts finalize band sticks under the 80px top bar.

## Elevation & Depth

Flat. Depth is tonal layering only: ground, then white panels with a 1px Rule border, then the black top bar. No ambient or lifted shadows anywhere.

**Shadow Vocabulary** (structural only, used as borders):
- `inset 0 0 0 1px #121212`: The budget meter's ink frame, drawn as an inset so it sits over the segments and is never clipped.
- `inset 0 0 0 1px #d62828`: Doubles the 1px red border of an invalid input to a 2px error edge.

### Named Rules
**The Ruled Not Raised Rule.** Separation comes from 1px rules and a heavier 1px Ink rule that opens a decision band (verdict, finalize, export file, each take). A notice inside a panel is a band between a 2px Cap Red top rule and a 1px Rule bottom, never a card inside a card.

## Shapes

One radius, 2px, on panels, buttons, fields, chips, cap messages and video frames: square enough to read as equipment. Swatches are square with no radius. The meter is a hard rectangle; its cap edge is a 2px red bar standing 4px proud of the strip top and bottom. The disclosure chevron in the narrow tally is drawn from two 1.5px borders, not a glyph. Video frames are 9:16 and black until a render arrives.

## Components

### Buttons
Plain equipment controls: 44px tall (36px small), 2px radius, 14px semibold label, 16px side padding (12px small).
- **Primary:** Full-Quality Blue fill, white text; hover #1a43b3, active #163a9b. One per decision: "Plan it", "Approve 1,872 credits and start rendering", "Approve the remaining 3 and render full quality".
- **Secondary:** White fill, 1px Ink border, Ink text; hover Ground, active Rule.
- **Disabled:** Ground fill, Rule border, Ink Muted text, not-allowed cursor. Busy buttons set `aria-busy` and a progress cursor.
- **Priced buttons** carry their price inside the label after a 10px hue swatch (white-outlined inside the blue button) so the button names its cost and kind.
- Background transitions 120ms on `cubic-bezier(0.16, 1, 0.3, 1)`.

### Inputs
White, 1px Field Border, 2px radius, 44px min height, 8px by 12px padding, 16px text. Hover turns the border Ink; invalid adds Cap Red as a 2px edge with a Cap Text message (14px, 500); disabled uses Ground and Rule. Labels 14px semibold above, hints 12px Ink Muted below. Checkboxes and radios are native at 18px with `accent-color` Full-Quality Blue.

### Navigation (top bar and step tabs)
Black bar, 56px (80px two-row on narrow screens). Product name 16px bold left; five plain step tabs (Idea, Plan, Drafts, Final, Export) at 14px, On-Ink Muted, current step white bold with a 2px white underline, unreachable steps On-Ink Unavailable and not links. Focus inside the bar is a white ring drawn inset. A skip link to the work area appears on keyboard focus.

### Demo chip
Outlined, unfilled: 1px On-Ink Muted border, 2px radius, 4px by 8px padding, 12px semibold white "Demo: nothing is charged", pinned right in the top bar.

### Panels
The work panel (32px padding, 24px by 16px on narrow) and the tally panel (24px) are white with a 1px Rule border and 2px radius. Nothing nests a panel inside a panel.

### Tally panel and budget meter (signature)
Leads with the 20px "Tally" title, then the budget meter: a 28px strip, white track, inset ink frame, segments spent / reserved / forecast, a 2px red cap edge, a right-aligned bold Cap Text "Cap 2,500" label beneath, a legend of 10px swatches with tabular counts, and a one-line gloss of "headroom after forecast". A 24px spill zone right of the cap shows overrun in red and writes its size. Then a figures table (Predicted, Spent, Saved, Left in budget) in 20px semibold tabular figures, each row with a fixed 16px swatch slot, a basis tag and its formula beneath. Then savings by source, the baseline formula and the re-roll rate with its source. On narrow screens the explanations fold into a "Savings and baseline" disclosure.

### Tables
Shots, forecast breakdown and receipt tables: collapsed borders, 1px Rule between rows, a 1px Ink rule under the header row and over totals, 12px Ink Muted headers, right-aligned tabular credit columns, formulas in 12px muted under each figure. Below 720px the shots table becomes one labelled block per shot.

### Takes (Drafts contact sheet)
Three across (one below 1080px). Each take opens with a 1px Ink top rule, title and status, a 9:16 black frame (max 11rem), description, meta, next action with its hue swatch, and buttons aligned at the foot. While rendering, a 4px bar in the render's hue (cyan draft, blue full quality) runs along the frame's foot (1.4s loop); with reduced motion it is a static full-width bar.

### Messages
Cap messages (errors, over-budget, overrun): Cap Tint fill, 1px Cap Red border, 2px radius, 12px padding, 14px Ink text. The over-budget tag beside a total says it in words ("Over budget") in 12px bold Cap Text on Cap Tint. The pause notice and the failed-drafts notice are flat bands under a 2px Cap Red rule with a 20px Cap Text title.

## Do's and Don'ts

### Do:
- **Do** draw money as fills against the budget: spent Ink, reserved #e3c800, forecast #bfbfbf, headroom white, cap a 2px #d62828 edge.
- **Do** set every credit figure in tabular numerals and print its basis and its backend formula beside it, verbatim.
- **Do** key every hue with words: a 10px square swatch with a 1px Ink outline followed by an Ink label.
- **Do** use Full-Quality Blue (#1f4fd1) for the one primary action per decision and for focus rings (2px, 2px offset).
- **Do** separate with 1px #d5d5d0 rules and a 1px Ink rule over decision bands; keep the 2px radius everywhere.
- **Do** keep controls at a 44px minimum target.
- **Do** honour `prefers-reduced-motion`: the chevron turns instantly and the render bar stops moving.

### Don't:
- **Don't** give a bar hue a second meaning, and don't use yellow for anything but reserved credits (and text selection); demo mode is an outlined chip with words.
- **Don't** use bar hues as text colour, backgrounds of large areas or decoration; Cap Text #b01f1f is the only coloured text.
- **Don't** add drop shadows, rounded cards, gradients or a card inside a panel.
- **Don't** set hero-size numbers; the largest figure is 20px and the largest type is the 28px screen title.
- **Don't** use characters outside the Archivo subset (summation, approximately, arrow signs) or icon glyphs; write the word or draw the shape in CSS.
- **Don't** introduce a second typeface or a system display face.
