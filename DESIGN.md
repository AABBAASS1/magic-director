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
  on-ink-unavailable: "#90908a"
  primary-on-ink: "#6f93ff"
  tint: "rgba(18, 18, 18, 0.06)"
  tint-strong: "rgba(18, 18, 18, 0.11)"
  topbar-material: "rgba(18, 18, 18, 0.94)"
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
    lineHeight: 1.1
    letterSpacing: "-0.022em"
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
    backgroundColor: "{colors.tint}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.radius}"
    padding: "0 16px"
    height: "44px"
  button-secondary-hover:
    backgroundColor: "{colors.tint-strong}"
  button-disabled:
    backgroundColor: "{colors.tint}"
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
    backgroundColor: "{colors.topbar-material}"
    textColor: "{colors.on-ink}"
    height: "56px"
    padding: "0 24px"
  demo-chip:
    textColor: "{colors.on-ink}"
    typography: "{typography.caption}"
    rounded: "{rounded.radius}"
    padding: "4px 8px"
  tally-rail:
    width: "320px"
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

The run screen is an instrument, and money is what it measures. The world is a broadcast colour-bar test card: a light neutral ground that the work sits directly on, a near-black translucent bar across the top, and a fixed set of saturated bar hues that each mean exactly one thing about credits. Nothing is decorative. A hue appears only as a fill (a meter segment, a 10px key, a render-progress bar) with ink words beside it, so colour is a key to the numbers, never a mood.

The signature is the budget meter: a single strip whose full width is the budget, filled left to right with spent (ink), reserved (yellow), forecast still to spend (75% grey) and headroom (white), closed by a red 2px hard-cap edge labelled with the budget. A forecast over budget spills past that edge in red and writes its size. Everything else in the system is quieter than the meter: tables with plain rules, tabular figures, formulas set small and verbatim under the numbers they produce.

The system refuses the category default: a grey SaaS card grid with one blue accent, big hero numbers, soft shadows and rounded cards. Nothing is boxed: groups come from space, alignment and type, corners are 2px, and the biggest type on any screen is a 28px screen title. Each screen leads with one heading, one line of context, the key numbers and one blue primary action; every formula and definition is one level deeper, behind a single "Show the math" disclosure per area.

**Key Characteristics:**
- One ground, no panels; a translucent black top bar. No shadows, no card in a card.
- Seven bar hues, one meaning each, shown only as fills keyed by ink words.
- Every credit figure in tabular numerals with its basis (estimate or actual); its formula one click deeper, verbatim.
- One typeface, Archivo, at six sizes; weight carries hierarchy, not scale.
- A sticky 320px tally rail on every screen, led by the budget meter, unboxed.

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
- **Ground** (#f1f1ee): The one page surface; the work and the tally sit directly on it.
- **Tint** (Ink at 6%, hover 11%): Secondary buttons, disabled controls, suggestion wells, the full-quality progress track. A quiet fill instead of a box.
- **Panel White** (#ffffff): Fields and headroom in the meter (no longer a panel colour).
- **Rule** (#d5d5d0): Table rules only, where they map rows.
- **Ink** (#121212): Text, the top bar (as a 94% translucent material), spent credits, the switched-off 9:16 video frame.
- **Ink Muted** (#55554f): Secondary text, hints, formulas, table headers (7:1 on white).
- **Field Border** (#8a8a84): Resting edge of inputs, selects and textareas (3.5:1 on white).
- **On-Ink** (#ffffff), **On-Ink Muted** (#b9b9b3), **On-Ink Unavailable** (#90908a, 5.1:1 on the bar at its lightest): Text on the black bar: current step, other steps and the demo chip outline, steps not reached yet.
- **Primary On Ink** (#6f93ff): The primary blue lifted for the black bar: the small "next step" mark in the step nav.

### Named Rules
**The One Hue, One Meaning Rule.** Each colour-bar hue owns a single credit meaning and appears only where that meaning is shown. Blue is the one shared hue: full quality and the primary action are the same decision. If a new state needs a colour, it gets words, not a hue already taken.

**The Fill Not Text Rule.** Bar hues are fills with ink labels (meter segments, 10px swatches with a 1px ink outline, progress bars). The only coloured text is Cap Text red for errors and the cap label.

**The Demo Is Words Rule.** Demo mode is an outlined chip on the black bar (1px On-Ink Muted outline, no fill) reading "Demo: nothing is charged" ("Demo" on narrow screens, full sentence kept for screen readers). Yellow cannot mark demo mode because yellow means reserved credits.

## Typography

**Sans Font:** Archivo (self-hosted variable woff2, weights 400 to 700, latin and latin-ext subsets), falling back to system-ui. A sturdy grotesque with broadcast-caption plainness; one family for every role.

### Hierarchy
- **Display** (700, 28px, 1.1, -0.022em): Screen titles only ("Plan and cost", "Drafts"). Tracking is size-specific: large type tightens, small type stays at 0.
- **Headline** (700, 20px, 1.2, -0.012em): Section titles, the plan's total, pause and failure titles.
- **Group label** (700, 14px, Ink Muted): Rail and group names ("Tally", "Recent runs", "What this run cost"); quieter than a headline so the numbers lead.
- **Figure** (600, 20px, tabular, -0.01em): The tally's headline credit figures; quiet figure tables drop to 16px.
- **Body** (400, 16px, 1.5): Running text, field values, the idea textarea.
- **Label** (600, 14px, 1.2): Buttons, field labels, step tabs (500, current step 700), tables set at 14px with 1.35 leading.
- **Caption** (600, 12px, 1.35): Table headers, basis tags ("estimate", "actual"), shot status, the demo chip, meter legend.
- **Formula** (400 to 500, 12px, 1.35, tabular, Ink Muted): Backend formulas, verbatim, under the figure they produce.

### Named Rules
**The Tabular Rule.** Every credit number is set in tabular figures (`.num`, every `table`, every `.input`), so columns of credits line up by digit.

**The Subset Rule.** Only characters inside the self-hosted Archivo subset are used. Words replace the summation, approximately and arrow signs ("sum of", "about", "to"); the minus sign (U+2212) and multiplication sign are covered and stay.

## Layout

A two-column workspace, max 1280px, centred with 24px gutters and 48px above: the work (fluid, no panel) left and the tally rail (320px, no panel) right, 48px apart, top-aligned. The rail is sticky at top-bar height plus 48px. The top bar spans the full width with its content on the same 1280px measure, so the product name lines up with the work.

Spacing runs on a 4px-based scale (4, 8, 12, 16, 24, 32, 48). Screens stack with 24px between bands (Plan uses 32px); inside a band 8 to 16px. Prose keeps a 60 to 68ch measure even inside the wide Plan screen.

Breakpoints, observed: at 1100px the Plan settings fields go from three columns to two; at 1080px the Drafts contact sheet goes from three 9:16 frames across to one per row; at 900px the workspace becomes one column with 16px gutters, the rail stops sticking, and the work comes first on every screen (its primary action in the first view), the tally after it; at 720px the top bar wraps to two fixed rows (80px total: name and chip, then the scrolling step tabs) and the shots table becomes labelled blocks; at 560px fields and pause controls go full width and recent runs stack.

Narrow screens keep the paid decision in reach: the Drafts finalize band sticks under the 80px top bar as a translucent ground layer, so shots scroll visibly under it.

## Elevation & Depth

Flat, with one material. The ground carries everything; the top bar is a translucent layer (Ink at 94%, `backdrop-filter: blur(20px) saturate(180%)`) with content scrolling under it and no divider at its edge. It turns solid Ink when the browser lacks backdrop-filter, under `prefers-reduced-transparency: reduce`, and under `prefers-contrast: more` (plus a white bottom edge). No ambient or lifted shadows anywhere.

**Shadow Vocabulary** (structural only, used as borders):
- `inset 0 0 0 1px #121212`: The budget meter's ink frame, drawn as an inset so it sits over the segments and is never clipped.
- `inset 0 0 0 1px #d62828`: Doubles the 1px red border of an invalid input to a 2px error edge.

### Named Rules
**The Space Not Boxes Rule.** Groups come from spacing, alignment and type hierarchy, not containers: at most one surface level per region, no card in a card, and rules only where they map structure (table rows). The one exception keeps a meaning: a paused or failed notice opens with a 2px Cap Red rule, because red means the cap.

**The Math One Level Deeper Rule.** Every number stays checkable by hand, but formulas, definitions and per-shot reasons sit behind one "Show the math" disclosure per area (tally rail, Plan, Final money story, Export receipt), closed by default, the backend's text verbatim inside. The first view shows the figures, not their derivation.

**The One Next Step Rule.** Each screen has exactly one blue primary, the visually dominant control (48px, 16px label). Everything else is a quiet tint or a text action. The step nav says where you are (underline) and where the run's work waits (a small blue "next" mark), and dims steps the run has not reached.

## Shapes

One radius, 2px, on panels, buttons, fields, chips, cap messages and video frames: square enough to read as equipment. Swatches are square with no radius. The meter is a hard rectangle; its cap edge is a 2px red bar standing 4px proud of the strip top and bottom. The "Show the math" chevron is drawn from two 1.5px borders, not a glyph. The step nav's "next" mark is the one round shape: a 6px dot. Video frames are 9:16 and black until a render arrives.

## Components

### Buttons
Plain equipment controls: 44px tall (36px small), 2px radius, 14px semibold label, 16px side padding (12px small).
- **Primary:** Full-Quality Blue fill, white text, 48px tall, 16px label, 24px side padding; hover #1a43b3, active #163a9b. Exactly one per screen: "Plan it", "Approve 1,872 credits", "Approve the remaining 3 and render full quality", "Raise budget to 1,872 and continue", "Download MP4". Disabled it stays blue at 40% opacity, so the next step is still recognisable.
- **Secondary:** Tint fill (Ink 6%), no border, Ink text; hover Ink 11%. With `prefers-contrast: more` it gains a 1px Ink border.
- **Text action:** underlined 14px semibold link-style control ("See the receipt", "Start a new run", "Show the math").
- **Disabled:** Tint fill, Ink Muted text, not-allowed cursor. Busy buttons set `aria-busy` and a progress cursor.
- **Priced buttons** carry their price inside the label after a 10px hue swatch (white-outlined inside the blue button) so the button names its cost and kind.
- **Press feedback** starts on pointer-down: `scale(0.97)` over 100ms ease-out. Background transitions 120ms on the settle curve `cubic-bezier(0.22, 1, 0.36, 1)`. Reduced motion keeps the colour change and drops the scale.

### Inputs
White, 1px Field Border, 2px radius, 44px min height, 8px by 12px padding, 16px text. Hover turns the border Ink; invalid adds Cap Red as a 2px edge with a Cap Text message (14px, 500); disabled uses Tint with no border. Hints are one or two words at most ("The hard cap, in credits.", "Optional."); the Ctrl+Enter shortcut is announced with `aria-keyshortcuts`, not a visible line. Labels 14px semibold above, hints 12px Ink Muted below. Checkboxes and radios are native at 18px with `accent-color` Full-Quality Blue.

### Navigation (top bar and step tabs)
Translucent black bar, 56px (80px two-row on narrow screens), sticky, content scrolling under it. Product name 16px bold left; five plain step tabs (Idea, Plan, Drafts, Final, Export) at 14px, On-Ink Muted, current step white bold with a 2px white underline. The step where the run's work waits, when you are elsewhere, carries a 6px Primary On Ink dot and ", next" for screen readers; steps after it are On-Ink Unavailable (still links). Before a run exists the later steps are plain text, not links. A finished run marks nothing as next. Focus inside the bar is a white ring drawn inset. A skip link to the work area appears on keyboard focus.

### Demo chip
Outlined, unfilled: 1px On-Ink Muted border, 2px radius, 4px by 8px padding, 12px semibold white "Demo: nothing is charged", pinned right in the top bar.

### Panels
None. The work area and the tally rail have no fill, border or padding of their own (owner feedback, 2026-12-14: "everything is very box set"). Separation is the 48px gap between them.

### Tally panel and budget meter (signature)
Leads with a quiet 14px "Tally" group label, then the budget meter: a 28px strip, white track, inset ink frame, segments spent / reserved / forecast, a 2px red cap edge, a right-aligned bold Cap Text "Cap 2,500" label beneath, and a legend of 10px swatches with tabular counts that keys only what the strip draws (a zero spent or reserved has no entry). A 24px spill zone right of the cap shows overrun in red and writes its size. Then four figures (Predicted, Spent, Saved, Left in budget) in 20px semibold tabular figures, each row with a fixed 16px swatch slot and a basis tag, no rules between them. Then one "Show the math" disclosure, closed on every screen size: "Left in budget = budget − spent − held", the headroom gloss, savings by source with formulas, the baseline formula(s) and the re-roll rate with its source and definition. Before any run, the Idea rail shows the empty meter without a legend and "No run yet."

### Tables
Shots, forecast breakdown and receipt tables: collapsed borders, 1px Rule between rows and under the header (no Ink rules), 12px Ink Muted headers, right-aligned tabular credit columns. The shots table shows the description, model, length, draft and full-quality prices and the decision key; prompts sit behind "Show prompts" and each shot's draft reason behind the Plan's "Show the math" with the forecast breakdown. The receipt shows renders and credits; each shot's charge formula is behind the Export's "Show the math". Below 720px the shots table becomes one labelled block per shot.

### Takes (Drafts contact sheet)
Three across (one below 1080px), no rule and no card: each take is a column anchored by its frame. Title and status (status hidden visually when it is "Ready for review", since Approve already says so; kept for screen readers), kind key, a 9:16 black frame (max 11rem), description, renders count, next action with its hue swatch, and tinted Approve / Regenerate buttons aligned at the foot. While rendering, a 4px bar in the render's hue (cyan draft, blue full quality) runs along the frame's foot (1.4s loop); with reduced motion it is a static full-width bar.

### Messages
Cap messages (errors, over-budget, overrun): Cap Tint fill with a 1px Cap Red inset edge (errors) or no edge (over-budget well), 2px radius, 12px padding, 14px Ink text. The over-budget tag beside a total says it in words ("Over budget") in 12px bold Cap Text on Cap Tint. The pause notice and the failed-drafts notice open with a 2px Cap Red rule and a 20px Cap Text title, no closing rule.

### Show the math (disclosure)
A native `details` with a 14px semibold summary "Show the math" (44px target, authored chevron). One per area, closed by default. The body is 12px Ink Muted tabular text with the backend's strings verbatim and settles in on `cubic-bezier(0.22, 1, 0.36, 1)` over 320ms from 4px above (critically damped, no overshoot); with reduced motion it only fades.

## Do's and Don'ts

### Do:
- **Do** draw money as fills against the budget: spent Ink, reserved #e3c800, forecast #bfbfbf, headroom white, cap a 2px #d62828 edge.
- **Do** set every credit figure in tabular numerals with its basis, and keep its backend formula verbatim one level deeper, in that area's "Show the math".
- **Do** key every hue with words: a 10px square swatch with a 1px Ink outline followed by an Ink label.
- **Do** use Full-Quality Blue (#1f4fd1) for the one primary action per screen and for focus rings (2px, 2px offset).
- **Do** group with space, alignment and type; use 1px #d5d5d0 rules only between table rows; keep the 2px radius everywhere.
- **Do** lead each screen with one heading, one line of context, the key numbers and one primary; cut any sentence that repeats what a label, button or number already says.
- **Do** keep controls at a 44px minimum target.
- **Do** honour `prefers-reduced-motion` (no press scale, no slide; fades only, the render bar stops), `prefers-reduced-transparency` (solid top bar and finalize band) and `prefers-contrast: more` (solid bar, bordered secondary buttons).

### Don't:
- **Don't** give a bar hue a second meaning, and don't use yellow for anything but reserved credits (and text selection); demo mode is an outlined chip with words.
- **Don't** use bar hues as text colour, backgrounds of large areas or decoration; Cap Text #b01f1f is the only coloured text.
- **Don't** add drop shadows, rounded cards, gradients, bordered panels or a card inside anything.
- **Don't** put explanatory paragraphs, definitions or formulas in the first view; they belong behind "Show the math".
- **Don't** set hero-size numbers; the largest figure is 20px and the largest type is the 28px screen title.
- **Don't** use characters outside the Archivo subset (summation, approximately, arrow signs) or icon glyphs; write the word or draw the shape in CSS.
- **Don't** introduce a second typeface or a system display face.

## Refinement log

**2026-12-14, calmer UI (owner feedback).** After running the app, the owner said everything looked "very box set" and that there was "too much text ... I don't know where to go", and asked for Emil Kowalski's apple-design approach on top of impeccable. The world, the hues and their meanings, Archivo, the budget meter as signature and every backend number stay. What changed: the white work and tally panels are gone (Space Not Boxes); formulas, definitions, per-shot reasons and prompts moved behind one closed "Show the math" per area (Math One Level Deeper); each screen has one dominant blue primary and quiet tinted secondaries, and the step nav marks the next step (One Next Step); the top bar became a translucent material with solid fallbacks; buttons give on press; disclosures and notices settle in on a critically damped curve; display tracking tightened to -0.022em at 28px. Visible words in the first 1440x900 view fell by at least half on every screen (report: `.superpowers/sdd/2026-12-12-phase-1-demo-slice/ui-cleanup-report.md`). The generated sidecar `.impeccable/design.json` still describes the boxed version until it is regenerated.
