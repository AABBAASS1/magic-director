# UI cleanup report: calmer UI, fewer boxes, less text, one clear next step

Date: 2026-12-14. Branch: claude/project-thread-4xs48x (committed, not pushed).

## Why

The owner ran the app and said: "Everything is very box set. Use the impeccable, use the Apple UI thing ... Make it look better. Also, there's a lot of text ... I don't know where to go. Genuinely, it's too much text."

Skills applied: Emil Kowalski's apple-design (§16 purpose, simplicity not minimalism, wayfinding, direct labels; §12 translucent bar, no hard divider; §15 size-specific tracking; §1 press feedback on pointer-down; §4 critically damped motion; §14 reduced motion / transparency / contrast) and the project's impeccable skill (context loaded; distill, quieter, layout, clarify, craft-floor read). This is a refinement of the approved "broadcast test card" world: hue meanings, Archivo, the budget meter with its red cap edge, and every backend number are unchanged.

Impeccable interview step: this run is a delegated subagent and cannot ask the owner, so the decisions were inferred from the owner's quoted feedback, the direction contract and DESIGN.md (substitution disclosed per the skill's autonomy directive). Critique: `⚠️ DEGRADED: single-context (delegated read-only run)`, Assessment A inline (screenshots below), Assessment B via `impeccable detect`. Questions skipped: delegated run.

## What changed

- **No boxes.** Work area and tally rail lost their white panels and borders; they sit on the ground, 48px apart. Decision bands lost their Ink rules; takes lost their top rule; the shots table, receipt and breakdown keep only light row rules. Secondary buttons are a quiet tint (Ink 6%), not white boxes with ink borders.
- **Far less text.** One "Show the math" disclosure per area, closed by default, holds the formulas and definitions verbatim: tally rail (left-in-budget formula, headroom gloss, savings by source, baseline, re-roll rate), Plan (forecast breakdown table, per-shot draft reasons, re-roll definition), Final money story (plain sentence, actual-baseline formula), Export (per-shot charge formulas). Prompts sit behind "Show prompts". Cut: the Idea lead paragraph (now one line), the Ctrl+Enter hint (now `aria-keyshortcuts`), the empty "No runs yet" section, the meter gloss, legend entries for zero segments, the Approve sub-sentence, the drafts progress explanations, the "draft skipped" card hint, the model line on review cards, the repeated "Ready for review" status (kept for screen readers), the paused "review continues" line and the raise hint, two pause-choice hints shortened.
- **Where do I go.** Exactly one blue primary per screen (48px, 16px label; disabled it stays blue at 40% so the next step is still visible). The step nav marks the step where the run's work waits with a blue dot and ", next" for screen readers, dims steps not reached, and marks nothing once the run is finished. Narrow screens put the work (and its primary) before the tally on every step.
- **Apple feel.** Translucent sticky top bar (Ink 94%, `backdrop-filter: blur(20px) saturate(180%)`), solid under `@supports not`, `prefers-reduced-transparency` and `prefers-contrast: more`. Press feedback `scale(0.97)` on `:active` (100ms ease-out). Screens, the pause notice, the coming-soon answer and "Show the math" bodies settle in on `cubic-bezier(0.22, 1, 0.36, 1)` over 320ms (critically damped, no overshoot); reduced motion fades only. Display type 28px / 1.1 / -0.022em, h2 -0.012em, small type at 0. Mobile Drafts finalize band is a translucent ground material.
- **Numbers.** The Plan's total line now shows the backend's baseline beside it ("1,872 of 2,500 budget  without drafts 1,944") so the pinned 1,872 / 1,944 / 72 are all in the first view. Final and Export show "2,016 baseline (actual) − 1,680 spent = 336 saved" up front.
- **Fresh clone.** `npm install` at the root now runs `scripts/ensure-deps.mjs` (postinstall): checks uv, creates `.env` from `.env.example` if missing, runs `uv sync --project backend` and `npm --prefix frontend install` when missing or older than their lock files. `npm run dev` runs the same check first (predev). README "Run it (fresh clone)" is one copy-paste block: clone, cd, `npm install`, `npm run dev`.

## Words in the first viewport (before -> after)

Counted by `/tmp/ie-shots/ui-after/flow.cjs`: words of every visible, non-screen-reader-only text node that intersects the viewport (closed disclosure content excluded), on fresh databases, same flow and same ideas.

| Screen | 1440x900 before | after | change | 390x844 before | after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Idea | 144 | 66 | −54% | 99 | 67 |
| Plan | 371 | 149 | −60% | 74 | 87 |
| Plan, over budget (300) | 352 | 162 | −54% | 71 | 100 |
| Drafts (ready) | 261 | 127 | −51% | 78 | 59 |
| Drafts after regenerating shot 2 | 261 | 127 | −51% | 78 | 59 |
| Final, rendering | 173 | 84 | −51% | 73 | 73 |
| Final, ready | 209 | 83 | −60% | 45 | 36 |
| Export | 208 | 101 | −51% | 53 | 76 |
| Paused at the cap (budget 300) | 260 | 129 | −50.4% | 72 | 80 |

Every screen meets the 50% target at 1440x900. At 390x844 some counts rose because the first view changed what it shows: before, narrow screens led with the tally (no task, no primary action in view); now they lead with the step's work and its primary button.

Pinned numbers (checked in the browser run): Plan shows 1,872, 1,944 and 72 in the first view; Final shows 2,016, 1,680 and 336.

## Screenshots

- Before: `/tmp/ie-shots/ui-before/{idea,plan,plan-over-budget,drafts,drafts-regenerated,final-rendering,final,export,paused}-{1440,390}.png`, word counts in `/tmp/ie-shots/ui-before/counts.json`.
- After: `/tmp/ie-shots/ui-after/` same names, plus `plan-math-open-1440.png` (both "Show the math" disclosures open, full page); counts in `/tmp/ie-shots/ui-after/counts.json`.
- 1440 at deviceScaleFactor 1, 390x844 at deviceScaleFactor 2. Stack: backend 8300, frontend 5473, `DATABASE_URL=sqlite:////tmp/ieui/imagine.db`, `MEDIA_DIR=/tmp/ieui/media`; servers stopped by pid afterwards.

## Tests (TDD)

RED first for: tally disclosure ("Show the math" closed, reveals the verbatim savings and baseline formulas; re-roll row inside), legend keys only drawn segments, Plan disclosure (reasons and forecast formulas hidden, revealed verbatim; prompts behind "Show prompts"), Plan one-primary, Plan baseline beside total, Idea `aria-keyshortcuts` and Plan-it-before-examples with one primary, Drafts one-primary and no extra hint, Final money-story disclosure and one-primary, Export formula disclosure, step-nav "next" mark (RED shown by mutating the ", next" text). The finished-run nav test and the empty Recent-runs test were written alongside the change.

Commands, all green at the end:
- `npm --prefix frontend test -- --run`: 140 passed (was 127).
- `npm --prefix frontend run build`: tsc and vite build pass.
- `npm --prefix frontend run lint`: oxlint, no findings.
- `.claude/skills/impeccable/scripts/impeccable detect --json frontend/src`: `[]`. URL scans at 1440x900 and 390x844 of Idea, Plan, Drafts (ready and paused), Final and Export: `[]` after raising On-Ink Unavailable to #90908a (the translucent bar lifted it to #1f1f1f, where #85857f was 4.4:1).
- `cd backend && uv run pytest -q`: 219 passed (no backend changes).

Fresh clone proof: `git clone /home/user/magic-director /tmp/freshui`, `.env` with `BACKEND_PORT=8400 FRONTEND_PORT=5573` (and a /tmp database), `npm install` (installed root, backend .venv, frontend node_modules), `npm run dev`: `/api/health` answered on 8400 and through the 5573 proxy, page 200; servers stopped by pid. A second clone without `.env` showed "Created .env from .env.example" and both installs.

## Files

- New: `frontend/src/components/ShowTheMath.tsx`, `scripts/ensure-deps.mjs`.
- Changed: tokens.css, global.css, Shell.tsx/.css, Layouts.tsx/.css, TallyPanel.tsx/.css, MoneyStory.tsx, PauseNotice.tsx/.css, all five screens (.tsx/.css) and their tests, steps.ts, package.json, README.md, DESIGN.md (new named rules Space Not Boxes, Math One Level Deeper, One Next Step; refinement log), `.impeccable/surfaces/frontend-src-app-tsx.md` (refinement section).

## Concerns

- `.impeccable/design.json` (generated sidecar) still describes the boxed version; regenerate it with impeccable's document step when convenient.
- The 1,944 baseline in the tally rail moved behind "Show the math"; it stays in the Plan's first view through the new "without drafts" figure.
- Mobile Plan shot blocks still list six labelled lines per shot; a later pass could fold Model and Length.
- `/impeccable critique` ran degraded (single context, no subagents allowed in this run).
