---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: []
---

# Surface brief: Imagine Engine run flow (Phase 1)

Scope: five screens (Idea, Plan + cost, Drafts, Final, Export) plus the tally panel on every screen. Mode: Operate. Audience and job: see PRODUCT.md. Build path: code-led. Owner approved direction "A: broadcast test card" on 2026-12-13. Owner UI reference material is still pending; when it arrives it becomes binding.

## Direction contract

THESIS: A working run screen where money is the instrument: every credit is drawn as a measured colour bar against a hard cap. Refuses the category default of a grey SaaS card grid with one blue accent and big hero numbers.

OWN-WORLD: Broadcast colour-bar test card. Light neutral ground (#F1F1EE) that the work and the tally sit on directly (no panels since the 2026-12-14 refinement), 1px #D5D5D0 rules only between table rows, 2px radius, a near-black (#121212) translucent top bar. Colour-bar hues each own one meaning and appear only as fills with ink labels: yellow #E3C800 reserved, cyan #00A9BA drafts, green #2E9E4C saved, magenta #B8168F re-roll assumption, blue #1F4FD1 full quality and the primary action, red #D62828 cap, overrun and errors, 75% grey #BFBFBF forecast not yet spent. Archivo (self-hosted, variable) for all text, tabular figures for every credit number. Standard web controls.

STORY: The visitor types an idea, sees each shot's cost and draft decision with its reason, sees the forecast against the cap, approves, reviews renders shot by shot (regenerate or approve), renders full quality, and downloads an MP4, always seeing predicted, spent, saved and remaining, with every formula verbatim.

FIRST VIEWPORT: Black translucent top bar: product name left, five-step run nav (Idea, Plan, Drafts, Final, Export) as plain tabs with the current step underlined and the step where the run's work waits marked "next", an outlined "Demo: nothing is charged" chip right (thin light outline on the black bar, no fill: yellow means reserved credits in the meter, so it cannot also mark demo mode, and the words say what demo means). Below: main work area left (the step's task), tally panel right rail 360px, sticky. The tally rail leads with the budget meter strip, then predicted / spent / saved / left in budget in tabular figures; savings lines with formulas, baseline formula, re-roll rate and its source sit behind one closed "Show the math". Every screen's first view: one heading, one line of context, the key numbers, one blue primary. On the Idea screen the primary action is "Plan it" under one textarea.

FORM: Signature move: the budget meter is a single colour-bar strip whose full width is the budget; segments in order spent (ink), reserved (yellow), forecast still to spend (75% grey), headroom (white); a red 2px hard-cap edge at the right labelled with the budget; a forecast that exceeds the budget runs past the edge in red. Grounded list position 7 of 7 (broadcast test card), seed:210c154e4b1b4c07 (degraded roll, no challengers).

FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

## Refinement (2026-12-14, owner feedback)

The owner ran the app and rejected two things: the boxed-panel look ("everything is very box set") and the wall of text ("there's a lot of text ... I don't know where to go"). He asked for Emil Kowalski's apple-design skill on top of impeccable. Kept: thesis, world, hue meanings, Archivo, the budget meter with its red cap edge as the signature, every number from the backend. Changed: no panels (space, alignment and type group the work); formulas, definitions, draft reasons and prompts one level deeper behind a single "Show the math" per area (tally, Plan, Final money story, Export receipt), closed by default; one dominant blue primary per screen with quiet tinted secondaries; a "next" mark in the step nav; a translucent top bar with reduced-transparency and higher-contrast fallbacks; press feedback and critically damped appearance motion, reduced-motion aware. On narrow screens the work comes before the tally on every step. DESIGN.md records the new named rules (Space Not Boxes, Math One Level Deeper, One Next Step).
