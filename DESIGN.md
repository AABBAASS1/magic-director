---
name: Imagine Engine
description: A credit-smart AI video agent on a slowly moving mist behind frosted glass, with airy Funnel Display headlines, an ink primary action and every credit shown as a lit visual against a hard cap.
colors:
  canvas: "#0d0b1a"
  card: "rgba(255, 255, 255, 0.07)"
  card-solid: "#1a1731"
  glass: "rgba(255, 255, 255, 0.09)"
  raised: "rgba(255, 255, 255, 0.16)"
  hairline: "rgba(255, 255, 255, 0.12)"
  ink: "#f4f2ff"
  ink-muted: "#bdb8dc"
  ink-faint: "#bab4da"
  violet: "#8b73ff"
  link: "#c9bfff"
  full-quality-blue: "#4da3ff"
  full-quality-text: "#a4d0ff"
  drafts-teal: "#3cc8de"
  drafts-text: "#86e4f1"
  reroll-purple: "#d98bf5"
  reroll-text: "#efc2fc"
  saved-green: "#4ade80"
  saved-text: "#6eeaa0"
  reserved-yellow: "#ffd24a"
  cap-red: "#ff6159"
  cap-text: "#ffaaa4"
  forecast-grey: "#a6a1cc"
  spent-lavender: "#cfc9f5"
typography:
  large-title:
    fontFamily: "-apple-system, BlinkMacSystemFont, SF Pro Display, SF Pro Text, system-ui, Segoe UI, Roboto, Helvetica Neue, sans-serif"
    fontSize: "2.125rem"
    fontWeight: 700
    lineHeight: 1.12
    letterSpacing: "-0.022em"
  title2:
    fontFamily: "system"
    fontSize: "1.375rem"
    fontWeight: 650
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  title3:
    fontFamily: "system"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.015em"
  body:
    fontFamily: "system"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.47
    letterSpacing: "-0.012em"
  subhead:
    fontFamily: "system"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.35
  footnote:
    fontFamily: "system"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.35
    letterSpacing: "0"
  caption:
    fontFamily: "system"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "0"
rounded:
  card: "22px"
  frame: "16px"
  field: "12px"
  pill: "999px"
spacing:
  space-4: "4px"
  space-8: "8px"
  space-12: "12px"
  space-16: "16px"
  space-20: "20px"
  space-24: "24px"
  space-32: "32px"
  space-48: "48px"
components:
  button-primary:
    background: "linear-gradient(180deg, #7157ec, #5233d4)"
    textColor: "#ffffff"
    rounded: "{rounded.pill}"
    height: "50px"
    padding: "0 24px"
    shadow: "inset 0 1px 0 rgba(255,255,255,.28), 0 1px 2px rgba(5,3,20,.5), 0 6px 14px rgba(5,3,20,.45)"
  button-secondary:
    backgroundColor: "rgba(139, 115, 255, 0.16)"
    textColor: "{colors.link}"
    rounded: "{rounded.pill}"
    height: "44px"
  button-reroll:
    backgroundColor: "rgba(217, 139, 245, 0.16)"
    textColor: "{colors.reroll-text}"
    rounded: "{rounded.pill}"
  input:
    backgroundColor: ""rgba(255, 255, 255, 0.08)""
    rounded: "{rounded.field}"
    height: "44px"
    focus: "solid dusk fill + 0 0 0 3px rgba(139,115,255,.55)"
  segmented-control:
    track: ""rgba(255, 255, 255, 0.08)""
    selected: "raised glass pill"
  card:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.card}"
    shadow: "inset 0 1px 0 rgba(255,255,255,.16), 0 1px 2px rgba(5,3,20,.4), 0 12px 32px rgba(5,3,20,.35)"
    padding: "24px"
  topbar:
    backgroundColor: "{colors.glass}"
    backdropFilter: "saturate(150%) blur(28px) brightness(0.55)"
    height: "60px"
---

> **2026-12-14, dusk mist (owner decision, Phase 2 Task 11).** The light "mist" below is replaced by a
> dark **dusk mist** that sits next to Magic Hour's own app: ground `#0d0b1a`, white type `#f4f2ff`, a slow
> indigo and violet sky with a warm horizon glow and low clouds (`layout/Ambient.tsx`, transform-only,
> still under reduced motion; the brighter "work light" is now violet), frosted glass at 7 to 16% white
> with a lit top edge and a `brightness(0.55)` backdrop so text stays legible over the horizon. Primary
> actions are a violet gradient; the current step is a raised glass pill. Blue means only full quality.
> Every credit hue is retuned for the dark ground (text >= 4.5:1, fills >= 3:1, proved by
> `frontend/scripts/contrast.mjs`, 84 pairs). A "Concept for Magic Hour" pill sits in the top bar; no Magic
> Hour logo, no claim of being official. Funnel Display and Funnel Sans stay. Where the sections below say
> white cards, ink pills, Apple-system hex values or light shadows, this note wins; the structure (one
> surface level, one primary, math one level deeper, where-am-I) is unchanged.

> **Previous direction (owner, 2026-12-14, after the Hark reference; superseded above): "mist".** A slow, transform-only
> mist of radial lights fills the window (`layout/Ambient.tsx`); a brighter blue light fades in
> while the backend is making something. Cards and top-bar pills are frosted glass over it.
> Type is Funnel Display for headlines and Funnel Sans for everything else, self-hosted (OFL).
> The primary action and the current step are ink pills, so blue means only full quality. The
> front door is one headline, one sentence and one docked pill input (Enter plans). Where the
> sections below disagree with this note, this note wins.

# Design System: Imagine Engine

## Overview

**Creative North Star: "Light Glass, Lit Numbers"**

Redesign, 2026-12-14, on the owner's instruction. After the second pass the owner said, verbatim: "you haven't got the boxes fixed and you haven't used the Apple design yet. Which is curved and gradients and visualizations and fonts, etc. and even blurs, etc." Earlier: "Everything is very box set ... too much text ... I don't know where to go." The previous world (the broadcast test card: 2px corners, flat, no shadows, Archivo, a black bar) is retired and is now an anti-reference.

The new world follows Apple's interface language (Emil Kowalski's apple-design skill on top of impeccable): the platform system face with optical sizing, a soft light canvas with a still colour mesh behind it, a frosted-glass top bar that content scrolls under, rounded material cards with soft layered shadows and no borders, pill controls that give under the press, and money shown as visuals before it is read as numbers: a capsule budget meter, a forecast ring, per-shot cost bars and a savings chart.

Product truth is unchanged: every number comes from the backend, every formula is reachable behind "Show the math", each screen has one primary action, and the cap is never decoration.

**Key Characteristics:**
- System type (SF on Apple devices) with size-specific tracking; 34px large titles.
- One surface level: rounded 22px cards on a lit canvas, hairlines inside, never a card in a card.
- A frosted-glass top bar with a pill step track; the current step is a raised white pill.
- Apple system colours, one credit meaning each, drawn as soft gradient fills.
- Four visualizations, each with a text alternative: capsule meter, forecast ring, cost per shot, savings.

## Colors

Apple's system palette, each hue owning one credit meaning, used as fills. Text stays ink; hues used as text are darkened variants that pass 4.5:1.

- **Full-Quality Blue** (#007AFF): full-quality renders, the primary action (as the #0A84FF to #0066DD gradient), focus rings, the forecast ring while within budget. As text on tints it is **Link Blue** (#0066CC).
- **Drafts Teal** (#30B0C7): drafts; flat, never a gradient (a teal gradient reads as decoration).
- **Re-roll Purple** (#AF52DE): re-roll assumption and Regenerate (a purple-tinted pill).
- **Saved Green** (#34C759): savings: the striped gap in the savings chart, the Saved key, approved status. As text **Saved Text** (#1F7A35).
- **Reserved Yellow** (#FFCC00): credits held for work in flight. Fill only.
- **Cap Red** (#FF3B30): the cap marker, overrun spill, errors, an over-budget ring. As text **Cap Text** (#C4170C).
- **Forecast Grey** (#C7C7CC): forecast not yet spent, and the "without drafts" bar.
- **Canvas** (#F5F5F7) under a fixed radial mesh of blue, teal, pink and purple at 6 to 12%.
- **Ink** (#1D1D1F), **Ink Muted** (#5E5E66, 7.4:1 on white), **Ink Faint** (#636369, column heads and steps not reached, 4.8:1 on the step track).
- **Fill** (118,118,128 at 12%, 20% hover): fields, segmented tracks, disclosure rows, the empty meter track.

### Named Rules
**The One Hue, One Meaning Rule.** Kept from the old world: each hue owns one meaning; blue is shared by full quality and the primary action because they are the same decision. The demo badge is a neutral grey pill (no hue).

## Typography

`-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", system-ui, "Segoe UI", Roboto, "Helvetica Neue", sans-serif` with `font-optical-sizing: auto`. Archivo is removed (its woff2 files were deleted from `frontend/public/fonts`); the system face covers every character, so the old Archivo subset rule is gone, but formulas still use words ("sum of") as the backend writes them.

- **Large title** 34px / 700 / -0.022em: screen titles.
- **Title 2** 22px / 650 / -0.01em: card titles (Shots, Settings, Receipt), pause title.
- **Title 3** 20px / 700: Tally, Recent runs, What this run cost.
- **Body** 17px / 1.47 / -0.012em.
- **Subhead** 15px / 600: buttons, figure labels, table text.
- **Footnote** 13px, **Caption** 12px (tracking 0): hints, legends, pills, formulas.
- **Numbers** `font-variant-numeric: tabular-nums` through `.num` (not on whole tables: tabular hyphens look spaced in some fallbacks).

## Layout

Workspace max 1320px: the work (fluid) and a 340px sticky tally card, 32px apart. Below 900px one column, work first. The top bar is 60px (100px two-row under 720px: name and demo pill, then the full-width step track). Cards stack 20px apart and rise in one after another (40ms stagger).

## Elevation & Depth

- **Card:** 86% white, `0 1px 2px rgba(0,0,0,.04), 0 8px 24px rgba(0,0,0,.06)`, 22px radius, no border.
- **Glass:** the top bar (72% white, `saturate(180%) blur(20px)`, a 0.5px light-catching shadow instead of a rule) and the narrow-screen Drafts finalize card. Solid under `prefers-reduced-transparency`, white with an ink edge under `prefers-contrast: more`.
- **Frame:** 9:16 video frames, 16px radius, `0 2px 6px rgba(0,0,0,.1), 0 12px 28px rgba(0,0,0,.14)`. An empty frame sits recessed (fill, inset shadow) until a render arrives.
- **Raised pill:** the selected step and segment, white with a small two-layer shadow.

### Named Rules
**The One Surface Rule.** Related content groups inside one card (inset-grouped); rows inside are separated by hairlines, never boxes; no card inside a card.

**The Math One Level Deeper Rule.** Kept: formulas, definitions, reasons and prompts sit behind one "Show the math" per area, closed by default, backend text verbatim.

**The One Next Step Rule.** Kept: one gradient primary per screen; secondaries are tinted pills. The Now / Next bar never adds a second primary: on the run's own step it points at the screen's primary (a tinted pill that scrolls to and focuses it) or only states the next step; on any other step its "Go to <step>" link is the primary, because that screen has none.

**The Where Am I Rule.** Every run screen answers, in under three seconds: where am I (step nav progress and a stage title such as "Review your drafts", "Your final video"), what is happening (the Now line), and what do I do (the Next line). Plain words, one short subtitle at most.

## Shapes

Continuous rounding scaled to size: cards 22px, video frames 16px, fields and disclosure rows 12px, segmented tracks 11px with 8px segments, everything interactive and every status a pill. Chevrons are authored from two rounded strokes. Dots (8px) key hues.

## Components

- **Buttons:** pills. Primary 50px, gradient blue, white text, soft blue shadow. Secondary 44px, blue tint with Link Blue text. Regenerate is the purple re-roll tint with its price in a small capsule. Press `scale(0.97)` over 100ms ease-out on pointer-down.
- **Inputs:** filled 12px rounded fields, no border; focus lifts to white with a 3px soft blue ring; invalid is a red tint with a red ring.
- **Segmented control** (final resolution): three radios in a rounded track, the choice a raised white pill (`role="radiogroup"`, labelled "Final resolution").
- **Show the math:** a full-width rounded fill row, Link Blue label, chevron turning 180 degrees; the body opens with height and opacity together (`::details-content`, `interpolate-size`), fade only under reduced motion.
- **Pills:** status and decisions ("Draft first" teal, "Full quality, draft skipped" blue, Approved green, Failed red, Over budget red).
- **Budget meter (signature):** a 14px capsule; gradient segments spent (graphite), reserved (yellow), forecast (grey) with 2px gaps; the empty track is headroom; a 4px rounded red cap marker ringed in white; overflow continues past it as a red capsule; segment widths animate (600ms, critically damped). Text alternative: the `role="img"` name from `meterDescription`.
- **Forecast ring:** 116px SVG donut, blue gradient arc (red when over), percent of budget in the centre, budget and a Within/Over budget pill beside it. Text alternative: "Forecast 1,872 credits, 75% of the 2,500 budget, within the budget".
- **Cost per shot** (Plan decision card): per shot a teal draft capsule and a blue full-quality capsule on one scale, with the pair's sum. Text alternative lists every shot's draft and full-quality cost.
- **Savings** (Final money story, Export): "Without drafts" grey bar and "Spent" blue bar on one scale; the gap between them striped green and keyed "336 saved". Text alternative: "Without drafts 2,016 credits, spent 1,680, 336 saved" (break-even and loss phrased too).
- **Shot cards (Drafts):** a contact sheet of 22px cards (auto-fill, min 15.5rem): title and status pill, kind dot, the rounded 9:16 frame, description, counts, Approve and Regenerate pills at the foot. While rendering a soft light in the render's hue sweeps the frame (static tint under reduced motion).

- **Now / Next bar (wayfinding):** a white material pill under the top bar on every run screen (a 22px card stacked in two rows on phones). Left: a live light (blue pulsing ring while the backend works, steady blue while it waits for you, red when paused or stopped, green when done; a steady halo under reduced motion) and the "Now" sentence in a polite live region. Right: "Next" and the one action. Words come from `src/lib/stage.ts` (`nowNext`, unit-tested for every run status), counts from shot statuses.
- **Step nav progress:** done steps carry a green check, the run's current step is Link Blue with a dot (pulsing while it renders), later steps are dimmed but named; the step you are viewing is the raised white pill. Screen readers hear ", done" and ", now".
- **How it works (Idea):** one rounded fill strip of four numbered steps (Describe your idea, Check the plan and cost, Review cheap drafts, Get the final video), the first a raised white tile with a Link Blue number, under the line "Make a vertical (9:16) Short or UGC ad from one idea."
- **Tally ring rule:** the ring shows the forecast against the budget only before anything is spent (centre label "forecast"); once credits are spent or the run is closed it shows spent against the budget (label "spent"). Its pill reads Within budget, Over budget, or Finished (green) once the run is closed.

## Do's and Don'ts

### Do:
- **Do** show money as a visual first (meter, ring, cost bars, savings) and keep the numbers beside it, each chart with a text alternative.
- **Do** group in one rounded card per job, hairlines between rows.
- **Do** keep one gradient primary per screen and tint everything else.
- **Do** honour reduced motion (fades only), reduced transparency (solid glass) and higher contrast (solid surfaces with ink edges).

### Don't:
- **Don't** bring back square corners, hard 1px borders on fields or tables, flat grey, a black bar, or Archivo.
- **Don't** nest cards, or glass on glass.
- **Don't** give a hue a second meaning, or put long text in the first view.
- **Don't** add gradient text or glow halos; shadows always carry an offset.

## Redesign log

**2026-12-14, wayfinding pass (owner: "when I open it, I should be able to know exactly where I'm at, what I can make, and how I should make it").** Added the Idea front door (what you can make, four-step strip), the Now / Next bar, step nav progress, stage titles, and the ring spent/forecast rule. Duplicate in-screen "Go to …" links were removed where the bar now carries them.

**2026-12-14, Apple-style redesign (owner instruction).** Replaced the broadcast test card with this world. Report: `.superpowers/sdd/2026-12-12-phase-1-demo-slice/apple-redesign-report.md`. The generated sidecar `.impeccable/design.json` still describes the old world until it is regenerated.
