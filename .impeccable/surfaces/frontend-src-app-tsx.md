---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: []
---

# Surface brief: Imagine Engine run flow (Phase 1)

Scope: five screens (Idea, Plan + cost, Drafts, Final, Export) plus the tally panel on every screen. Mode: Operate. Audience and job: see PRODUCT.md. Build path: code-led. Owner approved direction "A: broadcast test card" on 2026-12-13; on 2026-12-14 the owner replaced it with an Apple-style direction (below), which is now binding.

## Direction contract (replaced 2026-12-14, owner instruction)

REASON: The owner reviewed the calmer test-card build and said, verbatim: "you haven't got the boxes fixed and you haven't used the Apple design yet. Which is curved and gradients and visualizations and fonts, etc. and even blurs, etc." Earlier: "Everything is very box set ... too much text ... I don't know where to go." Redesign replaces the world; the broadcast test card (2px corners, flat, no shadows, Archivo, black bar) is now an anti-reference.

THESIS: A run screen where money is seen before it is read: the budget, the forecast, each shot's cost and the saving are drawn as rounded, lit visuals on light glass, with the exact backend numbers beside them and the formulas one level deeper.

OWN-WORLD: Apple interface language for the web (Emil Kowalski's apple-design: materials, typography, response, springs, accessibility). The platform system face (SF on Apple devices) with optical sizing and size-specific tracking; a #F5F5F7 canvas under a fixed, faint blue/teal/pink/purple radial mesh; a frosted-glass sticky top bar (72% white, saturate 180% blur 20px) with a pill step track; rounded 22px material cards with soft layered offset shadows and no borders, inset-grouped rows with hairlines; pill controls with press scale 0.97; filled 12px fields; Apple system colours with one credit meaning each: full quality and primary #007AFF, drafts #30B0C7, re-roll #AF52DE, saved #34C759, reserved #FFCC00 (fill only), cap and errors #FF3B30, forecast #C7C7CC.

STORY: Unchanged: idea, plan with each shot's cost and draft decision, approve against the cap, review renders (regenerate or approve), full quality, download; predicted, spent, saved and left in budget always in the tally.

FIRST VIEWPORT: Glass bar: mark and name left, pill step track centre (current step a raised white pill, the next step a blue dot), grey "Demo: nothing is charged" pill right. Work left, sticky tally card right (340px): Tally title, forecast ring with percent of budget, budget and a Within/Over budget pill; the capsule meter with cap marker and legend; four figures as hairline rows; one "Show the math" row. Each screen: a 34px large title, one line of context, one card per job, one gradient primary.

FORM: Four visualizations, inline SVG/CSS only, each with a text alternative: (1) capsule budget meter with gradient segments, rounded red cap marker and red spill past it, widths animating critically damped; (2) forecast ring (percent of budget, red when over); (3) per-shot cost capsules on Plan (teal draft, blue full quality); (4) savings bars on Final and Export (without drafts vs spent, the gap striped green). Motion: cards rise 8px and fade in over 300ms on cubic-bezier(.2,.8,.2,1) with a 40ms stagger, press feedback, the disclosure chevron turns and the body opens with height and opacity; all reduced to fades under prefers-reduced-motion. Glass turns solid under prefers-reduced-transparency; surfaces solid with ink edges under prefers-contrast: more.

KEPT: every number from the backend, formulas verbatim behind one "Show the math" per area, one primary per screen, the hue-per-meaning rule, the word cuts of the 2026-12-14 calmer pass.

FINISH: "unreviewed and undocumented is unfinished; this build ends with screenshots looked at, the detector run, DESIGN.md and this contract updated, and the report written"

## Update 2026-12-14: dusk mist (owner decision, Phase 2 Task 11)

REASON: the product must read as a feature that could ship inside Magic Hour, whose app is near-black with violet/indigo accents. Mode: Operate; colour world redesigned, structure kept.

OWN-WORLD: a dark dusk. Canvas #0d0b1a, ink #f4f2ff, a slowly drifting indigo and violet sky with a warm horizon glow and two low clouds behind frosted glass (white 7 to 16%, lit top edge, backdrop brightness 0.55). Transform and opacity only; still under prefers-reduced-motion; the work light (violet) still fades in while the backend works. Violet gradient primary (#7157ec to #5233d4, white text); the current step is a raised glass pill so the violet stays the screen's one action. Funnel Display and Funnel Sans kept.

COLOUR MEANINGS (one each, retuned for dark; proved by frontend/scripts/contrast.mjs): full quality blue #4da3ff, drafts teal #3cc8de, re-roll #d98bf5, saved #4ade80, reserved #ffd24a (fill only), cap #ff6159, forecast #a6a1cc, spent #cfc9f5. Text versions are lighter variants (>= 4.5:1), fills >= 3:1.

LABEL: "Concept for Magic Hour" pill in the top bar beside the demo chip. No Magic Hour logo, no claim of being official. Never Higgsfield's name, visuals or copy.

ACCESSIBILITY: reduced transparency swaps glass for solid #1a1731; higher contrast hides the sky and uses solid surfaces with light edges; reduced motion stops the sky.

## Update 2026-12-24: the canvas (owner decision, replaces the dusk mist)

OWN-WORLD: a run drawn as nodes on a light dot grid, picked by the owner from ten mockups. The dusk, the glass, the pills, the orb and Funnel Display are retired. DESIGN.md is the reference; docs/plans/2026-12-24-canvas-ui.md says why.

SIGNATURE: a shot that is fine runs straight to Final; a flagged one is large, outlined in orange, and its line goes through the fix. That is the only coloured line and the only primary button.

SCOPE: four screens (Idea, Plan, Drafts, Final). Export is part of Final's receipt.

COPY: labels and facts only, with a word limit per screen in src/test/wordBudget.test.tsx.
