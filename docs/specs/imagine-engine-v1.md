# PRD: Imagine Engine v1

- **Version:** V0.6
- **Date:** 2026-12-14
- **Status:** Draft, decisions agreed in planning; open items marked ⚠️ TBD
- **Repo:** `magic-director` (repo name kept for now)
- **Next step:** `superpowers:writing-plans`, then TDD build (see `CLAUDE.md`)

## 1. Revision history

| Version | Date | Change |
|---|---|---|
| V0.1 | 2026-12-12 | First draft from planning brainstorm |
| V0.2 | 2026-12-12 | Savings baseline, re-roll assumption and preset list decided |
| V0.3 | 2026-12-12 | Savings itemized by source; near-zero default case documented; premium preset defaults allowed with disclosure |
| V0.4 | 2026-12-12 | Per-shot draft policy (skip drafts that can't pay off); premium presets use 3 shots with their own stated budget |
| V0.6 | 2026-12-14 | Owner decisions: keep-on-idea loop (idea brief F2a, anchor frame F14, on-brief check F7, per-shot feedback F15); Magic Hour is the only video/image provider; vision check via OpenRouter; UI reads as a feature inside Magic Hour (dark "dusk mist", violet actions, "concept" label) and run screens get calmer (F16) |
| V0.7 | 2026-12-25 | Owner decisions: three photos of the main shot first, the user picks one (F14); a picture of every shot before any video (F17); an estimated percentage while planning and rendering (F18) |
| V0.9 | 2026-12-26 | Owner decision: delete a shot from the finished video; a rough request is enough, because the planner looks at the frames (F19) |
| V0.8 | 2026-12-25 | Owner decision after the first finished real run: change the finished video by typing (F19) |
| V0.5 | 2026-12-13 | After the run the tally adds an actual baseline, so `baseline (actual) − spent = saved` checks by hand; a budget pause offers "cover the next render" and "cover the rest"; forecast figures carry backend formulas, UI formulas avoid glyphs the font lacks (Σ, ≈, →) |

## 2. Background

Magic Hour is an AI video platform with strong models and its own pipelines (face swap,
lip sync, UGC ads), but no in-app agent. Users write prompts shot by shot, render at full
quality, and re-roll until something works. Every re-roll costs credits.

Imagine Engine is a credit-smart AI video agent: a pipeline that could live inside Magic
Hour as its in-app agent. It plans before it spends, renders cheap drafts first, checks
them automatically, and renders full quality only on approved shots. Every run shows
credits predicted, spent and saved.

**Headline:** it's extremely smart with credits, and it keeps the video on your idea.

**Positioning (owner, 2026-12-14):** it must read as a feature that could ship *inside*
Magic Hour, not a separate product: Magic Hour's API for every image and video, Magic Hour
credits and model names, and a look that sits next to their app. It keeps its own name
(Imagine Engine), carries a small "concept for Magic Hour" label, and never uses Magic
Hour's logo or claims to be an official product.

**Reference for behavior only:** Higgsfield's Supercomputer. Never copy Higgsfield's name,
visuals or copy.

## 3. Users and pain points

**Primary audience for v1:** Magic Hour decision-makers evaluating whether this pipeline
belongs inside their product. v1 must demo well: real Magic Hour pipelines, visible credit
savings, and a demo mode that runs without API keys.

**End user (who the pipeline serves):** a creator or marketer making short-form vertical
video (YouTube Shorts, UGC-style ads) on Magic Hour credits.

| Pain point | How v1 answers it |
|---|---|
| Re-rolls burn credits: vague or conflicting prompts fail and get re-rendered at full price | Prompt check + retry optimizer before any render; cheap drafts before full quality |
| No idea what a video will cost until the credits are gone | Credit forecast including likely retries, approved before anything is spent |
| Overspending by accident | User-set budget per run, hard cap enforced in code |
| Hard to know which model fits a shot | Per-shot model suggestion with a reason; optional side-by-side comparison |
| Bad shots are only noticed after full-quality render | Every cheap draft is checked against an editable idea brief by a vision model, with reasons; regenerate only the flagged shot |
| Product or character looks different in every shot | One cheap anchor image of the subject first; every shot animates from it (image-to-video) |
| Feedback means rewriting the whole prompt by hand | Per-shot feedback in plain words rewrites only that shot's prompt, re-priced before anything is spent |
| Publishing is a separate chore | Export: MP4, YouTube Studio handoff with AI-written metadata, or direct private upload |

## 4. Summary

| Item | Value |
|---|---|
| Platform | Web app (desktop browser first) |
| Users | Single user, local run, no auth |
| Screens | Idea → Plan + cost → Drafts → Final → Export |
| Recipes | Shorts/UGC only (with 3 presets) |
| Backend | FastAPI + SQLModel, typed, layered, tested |
| Frontend | React; UI follows the `impeccable` skill |
| Video and image provider | Magic Hour API only, behind a provider interface; fake provider for tests/demo |
| Planner LLM | OpenRouter (OpenAI-compatible); cheap DeepSeek model by default |
| Vision check | A cheap vision model via OpenRouter (Magic Hour has no text or vision model); cost in $, never Magic Hour credits |
| Core promise | Never spend more than the budget the user approved |

## 5. Architecture principles (binding)

1. **The LLM only plans.** Deterministic, tested code decides what gets rendered and what
   gets spent. The LLM never calls a paid render API directly.
2. **General core + recipes + output options.** The agent core (plan → check → forecast →
   approve → draft → check → final → export) is recipe-agnostic. Shorts/UGC is the only v1
   recipe. Export options are chosen at the end of a run.
3. **Providers behind interfaces.** Video providers and the planner each sit behind one
   interface, each with a fake implementation for tests and demo mode. Tests never call a
   paid API.
4. **Config, not code.** Model ids, ports and keys live in `.env` / config.
5. **Portable dev setup.** The app runs on a separate, more powerful machine: README run
   steps, `.env.example`, one command to start backend + frontend, servers bind to
   `0.0.0.0` with configurable ports.

## 6. User flow

| Step | Screen | User action | System action | Branch |
|---|---|---|---|---|
| 1 | Idea | Types an idea or script into one open prompt box ("What do you want to make?"), optionally picks a preset | Router classifies the request | Not a Short/UGC → friendly "coming soon" + offer the closest Shorts version |
| 2 | Plan + cost | Reviews shots, prompts, suggested models, forecast; edits budget; approves | Planner → schema validation → prompt check + retry optimizer → model suggestion → credit forecast | Forecast > budget → warning with cuts (e.g. lower final resolution, fewer/shorter shots) |
| 3 | Drafts | Reviews drafts per shot; approves, rejects, or runs a 2-model comparison on one shot | Renders cheap drafts; runs drift + frozen-subject checks; auto-regenerates only flagged shots within budget | Next spend would exceed the cap → pause and ask |
| 4 | Final | Watches the full-quality result | Renders full quality only for approved shots; assembles the video | Same cap rule |
| 5 | Export | Picks Download MP4, Open YouTube Studio, or Upload to YouTube | Generates title/description/tags; performs export | Upload not connected → OAuth connect flow |

Every screen shows the run's **tally panel**: credits predicted / spent / saved and remaining budget.

Data passed between screens is a single persisted **Run** (idea, recipe, preset, plan,
budget, forecast, shots, drafts, checks, finals, metrics, export result).

## 7. Features and acceptance criteria

### F1. Idea entry and recipe routing

One open prompt box. A cheap LLM call routes the request to a recipe. v1 has one recipe,
so routing answers "is this a Short/UGC video?"

- [ ] The Idea screen shows a single prompt box and the list of presets (F11); no recipe picker.
- [ ] A Short/UGC request (e.g. "15-second ad for a cold-brew can") routes to the Shorts/UGC recipe and proceeds to planning.
- [ ] A non-Short request (e.g. "a 20-minute documentary") shows a friendly "coming soon" message **and** a suggested Shorts version of the idea the user can accept with one click.
- [ ] Routing spends zero video credits.
- [ ] Router output is validated against a schema; invalid output follows the planner retry/fallback rule (F2).
- [ ] With the fake planner, routing is deterministic and covered by tests for both branches.

### F2. Planner (OpenRouter)

Turns the idea into a shot plan: shots, durations, tight prompts, and per-shot intent.

- [ ] The planner is called through one `Planner` interface with two implementations: OpenRouter and Fake.
- [ ] Default planner model is a cheap DeepSeek model via OpenRouter; small jobs (routing, prompt variants, YouTube metadata) use the same or a cheaper model. All model ids come from config/`.env` (`OPENROUTER_API_KEY`, planner model, small-job model, fallback model).
- [ ] Every plan is validated against a JSON schema (shots, duration per shot, prompt, model suggestion, reason).
- [ ] On invalid output: retry once with the same model; if still invalid, retry with the configured stronger fallback model (e.g. Sonnet via OpenRouter); if still invalid, the run stops with a clear error and **zero video credits spent**.
- [ ] A test proves no provider render call can be made for a plan that has not passed validation.
- [ ] Where a model supports strict JSON-schema output, the planner requests it; our own validation is always the guarantee.
- [ ] Each run logs: planner model(s) used, input/output tokens, LLM cost in $, validation failures, fallbacks used.
- [ ] The Fake planner returns fixed, schema-valid plans and is used in tests and demo mode.

### F2a. Idea brief (keep-on-idea, part 1)

Before any shot is written, the planner turns the idea into a short, editable **brief**: the
contract every later step is checked against.

- [ ] The brief has: `subject` (who or what the video is about), `product` (optional), `setting`, `style`, `hook`, `must_show` (1 to 5 short items, each with an id), and `avoid` (0 to 5 items). It is validated against a schema with the same retry and fallback rule as plans (F2).
- [ ] Every shot lists which `must_show` ids it `covers`; validation fails if any `must_show` item is covered by no shot.
- [ ] Shot prompts are written from the brief (subject, setting and style words appear in every prompt); a test with the fake planner checks this.
- [ ] The Plan screen shows the brief as a short checklist the user can edit before approval. Editing the brief re-plans only the prompts (zero credits) and re-prices the forecast; it is impossible after approval.
- [ ] Brief and plan are persisted with the run.

### F3. Prompt check and retry optimizer (preflight)

Fixes prompts that usually cause re-rolls before anything is rendered.

- [ ] For each shot, preflight generates 2–3 prompt variants and scores each with **deterministic rules** (v1). Rules include at minimum: subject, action and camera are each stated; no conflicting motion instructions; prompt length within a configured range.
- [ ] The highest-scoring variant becomes the shot's prompt; the user can see and switch to the other variants.
- [ ] The UI labels the value as a **rule score**, never as a success probability.
- [ ] The spec and UI state that v1 has **no historical success data**; logged runs (F12) are the data source for learning later.
- [ ] Each rule is unit-tested with passing and failing prompts.
- [ ] Preflight spends zero video credits.

### F4. Model suggestion per shot

- [ ] Each shot shows a suggested Magic Hour model with a one-line reason (e.g. "static product close-up, so the cheaper model is fine").
- [ ] Suggestions only use models available on the user's plan (free plans: `ltx-2.5`, `minimax-h3`, `wan-2.2` at 480p).
- [ ] The user can change the model per shot; the forecast (F5) updates immediately.
- [ ] Model choice and cost come from one model catalog (model id, resolutions, credits/sec, allowed durations, audio pricing) kept in config, not hard-coded in UI.

### F5. Credit forecast

- [ ] Before any spend, the Plan screen shows predicted total credits broken down by: drafts, expected re-rolls, final renders, extra pipelines (e.g. lip sync), and any comparison renders.
- [ ] Costs use Magic Hour's estimate endpoints where available, else the model catalog formula (credits/sec × seconds, resolution and audio multipliers).
- [ ] Expected re-rolls use a **50% re-roll rate on drafts**, labeled "assumption" in the UI. Once **10 or more runs** are logged, the rate is replaced by the observed rate from logged data (and the label says so).
- [ ] **Baseline** = every shot rendered at full quality, with the same re-roll rate applied at full-quality prices: `Σ shots (full_quality_cost × (1 + reroll_rate))`. Savings are measured against it and **itemized by source** (see "Savings by source" below).
- [ ] The tally panel shows each savings line with its formula and inputs, so every number can be checked by hand. Before the run, values are labeled **estimate**; after the run, **actual**.
- [ ] The Plan screen's forecast table shows each figure's formula verbatim, built by the backend (V0.5), e.g. "re-rolls = 0.50 × (sum of drafts over drafted shots + sum of full quality over skipped-draft shots), rounded up = 0.50 × (192 + 576) = 384". A re-roll is defined in the UI as "a shot rendered again because it missed: at draft price if it was drafted, at full price if not".
- [ ] Formulas shown in the UI spell sums as "sum of" and estimates as "(estimate)": the self-hosted Archivo subset has no Σ, ≈ or →, which would fall back to another font (V0.5). The maths notation in this spec is unchanged.
- [ ] If the forecast exceeds the budget, the screen warns and offers concrete cuts with their new totals (lower final resolution, cheaper model, fewer or shorter shots).
- [ ] Nothing is rendered until the user explicitly approves the forecast and budget.

#### Savings by source

Per shot `s`: `d_s` = draft cost (lowest resolution of the shot's model), `f_s` = full-quality cost (final
resolution), `a_s` = draft attempts, `r` = re-roll rate (0.5 assumption, or observed after 10+ runs).
Total saved = sum of the lines. Lines can be negative and are never clamped.

| Source | Estimate (before run) | Actual (after run) | Ships in |
|---|---|---|---|
| **Drafts caught**: bad takes caught at draft price instead of full price, minus the cost of drafting | `r × Σ(f_s − d_s) − Σ d_s` over drafted shots (skipped shots add 0; see draft policy) | `Σ (a_s − 1) × (f_s − d_s) − Σ d_s` over drafted shots | Phase 1 |
| **Prompt check**: re-rolls avoided by better prompts | `(r_without − r_with) × Σ f_s` from logged runs; **not estimated until 10+ runs** (shows count of prompt fixes, 0 credits) | same, from logged data | Phase 5 |
| **Model choice**: chosen model vs the recipe's reference model for that shot (reference named in the formula) | `Σ (f_ref,s − f_chosen,s) × (1 + r)` | same with the models actually rendered | Phase 5 |
| **Dropped shots**: shots cut from the plan after the first forecast | `Σ_dropped f_s × (1 + r)` | same | Phase 5 |

Before the run, the lines sum exactly to `baseline − predicted`. After the run, "Drafts caught" uses the
re-rolls that actually happened on this run, because a "caught" draft must be a real one.

After the run the tally also shows an **actual baseline**: the same outcome priced without drafts,
`Σ shots f_s × a_s` (every review render at full quality; a skipped shot's renders already were). For a
drafted shot `a_s·f_s − (a_s·d_s + f_s) = (a_s − 1)(f_s − d_s) − d_s`, its "Drafts caught" actual, so
`baseline (actual) − spent = saved` holds for Phase 1's drafts-only savings and is shown as one subtraction
(fake plan: no re-roll `1,296 − 1,488 = −192`; shot 2 regenerated once `2,016 − 1,680 = 336`). The estimate
baseline stays beside it, labelled as the forecast at approval. Once a run is finished or failed, the meter
shows no forecast still to spend.

#### Per-shot draft policy

"Drafts caught" for a shot is positive only when its full/draft price ratio is greater than `k = (1 + r) / r`,
which is **3** at `r = 0.5`. Magic Hour's cheapest models (e.g. `ltx-2.5`: 24 credits/s at 480p, 72 at 1080p) sit
exactly at 3, so drafting them can never pay off.

So the code decides per shot, in one tested function, before the forecast:

- **Draft first** when `f_s > k × d_s`.
- **Skip the draft** (render directly at full quality, reviewed the same way) when `f_s ≤ k × d_s`, or when `r = 0`.

- [ ] Each shot shows its decision and a one-line reason with the numbers (e.g. "Full quality (288) costs at most 3× the draft (96), so a draft can't pay off"; the decision label beside it already says "Draft first" or "Full quality, draft skipped", so the reason does not repeat it).
- [ ] The decision is re-made when the final resolution or the shot's model changes, and frozen when the user approves.
- [ ] A skipped shot's re-rolls are counted at full price in the forecast; it adds 0 to "Drafts caught".
- [ ] A property test proves the **estimated** savings never go below zero, for any shots, models, resolutions and `r` in (0, 1].
- [ ] **Actual** savings can still be negative (a drafted shot whose first draft was approved cost its draft and caught nothing). The UI must not hide that.

### F6. Budget and hard cap

- [ ] The user sets a budget **per run** on the Plan screen. Default: **2,500 credits**, editable.
- [ ] The budget is also shown as a % of the user's monthly plan. The app reads plan tier and available credits from `GET /v1/account`; it maps tier to monthly allowance where known, otherwise the user picks their plan once (stored locally).
- [ ] The hard cap is enforced in backend code, not the UI and not the LLM.
- [ ] Every paid call (drafts, re-rolls, comparison renders, final renders, extra pipelines) counts against the cap.
- [ ] A job is submitted only if `spent + reserved + quote(job) ≤ budget`. Reservations are released on failure (failed generations are not charged) and reconciled with actual charges.
- [ ] When the next job would exceed the cap, the run pauses and asks the user to raise the budget, cut scope, or stop. It never silently overspends.
  - [ ] The raise offers two budgets worked out by the backend: **cover the next render** (`spent + reserved + needed`, may pause again) and **cover the rest** (`spent + reserved + max(needed, predicted − spent − reserved)`).
- [ ] Property-based or exhaustive tests prove spend can never exceed the approved budget, including concurrent submissions and retries.
- [ ] Raising the budget mid-run requires explicit user confirmation and is logged.

### F7. Drafts, on-brief check (keep-on-idea, part 3), frozen-subject check

- [ ] Shots the draft policy (F5) marks "draft first" render a draft at the cheapest viable setting (e.g. 480p on the suggested model). Shots marked "skip draft" render once at full quality; that render is reviewed on the Drafts screen and reused as the final if approved.
- [ ] Each draft is checked automatically:
  - **On-brief (Phase 2):** 3 frames (start, middle, end) are sent with the brief and the shot's `covers` items to a vision model (OpenRouter, `VISION_MODEL`). It answers, per item, `seen` / `missing` / `unclear` with a one-line note, plus any `avoid` item it sees. Output is schema-validated (retry once, then fallback model, then the check is marked "not checked" and never blocks the user).
  - A shot is **flagged** when a covered `must_show` item is `missing` or an `avoid` item is seen. The flag shows the reason in words (e.g. "Logo missing").
  - **Frozen subject (Phase 4):** motion between sampled frames below a configured threshold → flagged.
- [ ] A flagged shot comes with a suggested prompt fix (one LLM call, zero credits) and its re-roll price. Nothing re-renders without the user's click in Phase 2 (`MAX_AUTO_RETRIES_PER_SHOT` defaults to 0); every re-roll goes through the SpendGate and the cap (F6).
- [ ] The check's cost is logged in $ per run (F12) and is never counted as Magic Hour credits.
- [ ] The user can approve or reject each shot; rejected shots can be regenerated (with an edited prompt if desired).
- [ ] The fake vision checker is deterministic, so tests and demo mode show a flagged shot without any API key. ⚠️ TBD: how often the real check agrees with a person, measured on real drafts in Phase 3.
- [ ] Checks run against fixture videos in tests (no paid calls).

### F14. Anchor frame (keep-on-idea, part 2)

- [ ] After approval and before drafts, one still image of the brief's subject (and product) is made with Magic Hour's AI Image Generator (9:16, cheapest model and resolution in the catalog, e.g. `z-image-turbo` at 640px, 5 credits) through the SpendGate. It is part of the forecast.
- [ ] The user can upload their own product photo instead (PNG/JPEG, at most 10 MB, type and size validated); then no anchor credits are spent.
- [ ] Every shot renders with Magic Hour **image-to-video** from the anchor, so the subject looks the same across shots. The catalog marks which models support image-to-video; the planner only suggests those.
- [ ] The Drafts screen shows the anchor image; the user can regenerate it once before drafts start (priced, through the gate).

- [ ] Added in V0.7: approval buys **three** photos of the main shot with different framings (`LOOK_TAKES`, 1 to 3). They appear as they finish. The user picks one, and it becomes the frame every shot is built from. "Make another" adds one more, once. The Plan screen says what the photos cost next to Approve, and the forecast, tally and cap all count them.

### F17. A picture of every shot before any video

- [ ] Once the look is picked, or the user uploaded a photo, one picture per shot is made from that frame and the shot's prompt with Magic Hour's AI Image Editor (cheapest editing model in the catalog, `flux-2-klein` at 640px, 5 credits), through the SpendGate.
- [ ] The run stops and shows all of them. No video is bought until the user accepts. A test proves it.
- [ ] Each picture can be made again for its price, shown on the button.
- [ ] Each clip starts from its own picture, so the preview is what gets animated. If a picture could not be made, that shot starts from the picked look.
- [ ] A plan priced before V0.7 keeps the flow and the price it was approved with. `SHOT_PREVIEWS=false` turns the pictures off.

### F18. Progress as a percentage

- [ ] Planning, photos, pictures, clips and finals show a percentage. It is made of finished steps, plus the time spent on the current step against how long that step usually takes.
- [ ] "Usually" is the median of recent runs on this computer, or a built-in guess until there are any. The screen says "About", because Magic Hour reports no progress of its own.
- [ ] A step never counts as finished before it is, so the number slows down when a step runs long, and never shows 100% early.

### F19. Change the finished video by typing

On the Final screen the user presses one shot, or leaves the whole video chosen, and types a
change in plain words ("a bit darker", "she smiles at the end").

- [ ] The LLM sorts the request into one of three: a **look** change (brightness, contrast, colour, warmth, vignette), a **remake** (what happens in the shot changes), or something the app can't do, which it says in one sentence. It never prices or buys anything.
- [ ] A look change costs **0 credits**: ffmpeg applies it on this computer. Every look is applied to the clip as it came from Magic Hour, never on top of an earlier look, so quality doesn't wear away and looks add up ("darker", then "warmer").
- [ ] A remake is a proposal first: which shots, the new prompt of each (editable), and the price. Only those shots are bought, through the SpendGate, after the user presses the price.
- [ ] When the change is about what is in the picture (not only how it moves), the shot's opening picture is changed first (5 credits, in the price), because a clip can't leave the picture it starts from.
- [ ] If the remake doesn't fit under the cap, the button says which cap it needs. Pressing it raises the cap to exactly that. Nothing raises it silently.
- [ ] The current video stays watchable while a remake runs. A shot that fails keeps its old clip and says so; the others are still used.
- [ ] Every change makes a new version. Earlier versions stay, cost nothing to go back to, and are never overwritten.
- [ ] Unless the user picks a shot, the words decide which shots change. The planner gets start, middle and end frames of every clip and the shot the player is on.
- [ ] When the user wants a fault fixed, the plan must name the fault and correct the opening picture. The new picture is checked before its clip is bought; if it is still wrong, the clip is not bought and the user is told what the picture cost.
- [ ] A shot can be deleted, by button or in words. It costs 0 credits, makes a new version, and the last shot can't be deleted.
- [ ] Remakes count in "spent" and on both sides of the savings sum, so the savings line still adds up.

### F15. Per-shot feedback (keep-on-idea, part 4)

- [ ] On the Drafts screen each shot has one feedback box ("Make the bottle bigger").
- [ ] Sending feedback makes one LLM call that rewrites **only that shot's prompt** from the brief, the old prompt and the feedback. The new prompt passes the same schema and prompt rules as a plan. A test proves every other shot's prompt is unchanged.
- [ ] The UI shows the old and new prompt and the re-roll price; the user confirms before anything is spent. Cancel keeps the old prompt.
- [ ] Feedback text, old and new prompt are stored on the shot (history), so the receipt can show what changed and why.

### F16. Look and feel inside Magic Hour

- [ ] Dark "dusk mist": a slowly moving deep indigo and violet sky behind frosted glass (transform-only motion, still under reduced motion), violet primary actions, white type. Blue keeps one meaning (full quality); colours that carry credit meanings keep contrast on the dark ground.
- [ ] Words follow Magic Hour's: credits, model names as they publish them, "Generate".
- [ ] A small "concept for Magic Hour" label in the top bar. No Magic Hour logo.
- [ ] Run screens are calm: one headline number and one primary action per screen, the tally folded into a compact glass summary that opens for detail, at most one "Show the math" per screen.

### F8. Optional 2-model comparison (one shot)

- [ ] From the Drafts screen, the user can compare 2 models side by side for **one** shot.
- [ ] Before it runs, the comparison's extra cost is shown and counted against the budget; it is blocked if it would exceed the cap.
- [ ] Each side shows the model, credits spent, and drift score.
- [ ] The user picks the winner; that model becomes the shot's model for the final render.

### F9. Final render

- [ ] Full-quality renders run **only** for shots the user approved.
- [ ] Final resolution is the one approved on the Plan screen.
- [ ] Shots are assembled into one vertical (9:16) video.
- [ ] The Final screen shows the video plus credits predicted / spent / saved for the run, with savings itemized as actual values.
- [ ] If a final render fails, only that shot is retried, within the cap.

### F10. Export

- [ ] **Download MP4:** downloads the final video file.
- [ ] **Open YouTube Studio:** generates an AI-written title, description and tags (small-job model), shows them with copy buttons, and opens YouTube Studio's upload page.
- [ ] **Upload to YouTube (owner's own channel):** connects via Google OAuth and uploads with the generated metadata through the YouTube Data API.
  - [ ] Default visibility is **private**. Note: videos uploaded from an unverified Google API project are locked to private until the project passes Google's audit; unlisted/public become available only after that.
  - [ ] OAuth tokens are stored locally and never logged or committed.
  - [ ] Upload failures (quota, auth expired, network) show a clear message and fall back to Download / Studio handoff.
- [ ] Generated metadata is editable before any export.
- [ ] Export spends zero video credits.

### F11. Shorts/UGC presets

- [ ] The recipe ships **3 presets** (each a tested template for shot structure, duration, pacing and default models/pipelines):
  1. **Product demo UGC ad**
  2. **Talking-head explainer** (lip sync)
  3. **Faceless storytelling Short with captions**
- [ ] Each preset has tests: produces a schema-valid plan with the Fake planner and a forecast within its stated default budget at its default settings.
- [ ] Presets may use Magic Hour pipelines (face swap, lip sync, UGC ads) through the provider interface.
- [ ] A preset may default to a **premium final model**. When it does, the Idea and Plan screens say so plainly (model name, that it is premium, and its effect on the forecast) before approval, and the user can switch to a cheaper model.
- [ ] Each preset's acceptance test checks its forecast against its **stated default budget**. A preset that needs more than 2,500 credits says so before approval.
- [ ] A preset on a premium final model uses **3 shots** and carries its **own default budget**, shown upfront on the Idea screen. The global default (2,500) does not change.

### F12. Run metrics and savings log

Logged on every run and shown in the UI; also the source for the demo video.

- [ ] Per shot: retries, first-try success (approved without regeneration), model, credits spent.
- [ ] Per run: credits predicted, spent, saved; first-try success rate; planner model(s), tokens, LLM cost in $, validation failures, fallbacks used; budget and any budget changes.
- [ ] Metrics persist (SQLModel) and can be exported (CSV or JSON).
- [ ] Credits saved is computed by tested code, line by line, from the formulas in F5 "Savings by source"; each line is persisted per run.

### F13. Demo mode

- [ ] With no API keys, the app runs end to end using the Fake planner and Fake video provider with bundled sample clips.
- [ ] Demo mode is clearly labeled in the UI.
- [ ] Demo runs show realistic credit numbers from the model catalog and log metrics like real runs.

## 8. Providers

| Interface | Implementations in v1 | Notes |
|---|---|---|
| `VideoProvider` | Magic Hour, Fake | Magic Hour includes text-to-video, image-to-video, the AI Image Generator (anchor frame) and its pipelines (face swap, lip sync, UGC ads). Methods cover: quote, submit, poll, fetch, cancel. Magic Hour supports an `Idempotency-Key` header; the provider sends the Job id as that key so a retried submit is never charged twice. |
| `Planner` | OpenRouter, Fake | Routing, brief, planning, single-shot rewrites, prompt variants, YouTube metadata. |
| `BriefChecker` | OpenRouter vision model, Fake | On-brief check of draft frames (F7). |
| `Exporter` | File download, YouTube Studio handoff, YouTube Data API upload | |

Magic Hour is the only real image and video provider (owner, 2026-12-14). The interface
stays so the fake provider can stand in for tests and demo mode.

## 9. Non-functional requirements

### 9.1 Reliability and failure handling
- Provider calls have timeouts and bounded retries; failed generations release budget reservations.
- A paid job whose submit outcome is unknown (crash or ambiguous provider error) keeps its credits reserved until resolved; only jobs never sent to the provider are released on restart.
- Runs persist after every state change and resume after a server restart.
- Planner or provider outage → clear error; no partial charge beyond completed jobs.

### 9.2 Performance
- Drafts render in parallel where the provider allows, within the cap.
- UI shows live per-shot status (queued / rendering / checking / done / flagged).

### 9.3 Security and privacy
- API keys and OAuth tokens only in `.env` / local storage; never logged, never committed.
- User scripts are sent to OpenRouter and its routed model provider; the README states this.
- Uploaded reference images: type and size validated.

### 9.4 Accessibility
- Keyboard-operable flow, visible focus, labeled controls, sufficient contrast; video players have accessible controls.

### 9.5 UI quality
- UI follows `impeccable`; `/impeccable critique` passes before any screen is called done; must not look AI-generated.
- Each screen verified in a real browser via the Playwright MCP.

### 9.6 Engineering
- Backend: FastAPI + SQLModel, layers API → services → domain → providers/persistence; fully typed; tested; TDD.
- Frontend: React.
- One command starts backend + frontend; servers bind `0.0.0.0`; ports configurable.

## 10. Out of scope for v1 (Later)

- Longer videos
- Long-form editing / timeline
- Teams (multiple users, shared runs, roles)
- Public multi-user YouTube upload (needs Google app verification)
- TikTok upload
- More recipes beyond Shorts/UGC, and more Shorts/UGC presets
- MCP server
- Ad / hook variations (re-running the plan with different hooks)
- Full UGC variation factory (8–12 batch)
- Public model comparison tool
- Learned retry optimizer (trained on logged runs)
- Second real video provider integration (non-Magic Hour)
- Auth, deployment, hosting

## 11. Open items

| Item | Owner | Notes |
|---|---|---|
| ⚠️ Frozen-subject threshold | Engineering | TBD until real drafts exist (Phase 4) |
| ⚠️ Vision model id and its agreement with a person | Engineering | Set in `.env`; measured on real drafts in Phase 3 |
| ⚠️ Plan tier → monthly allowance mapping | Engineering | TBD until real data; `/v1/account` returns tier + available credits |
| ⚠️ Default DeepSeek and fallback model ids | Engineering | TBD until real drafts; set in `.env` |
| ⚠️ Video assembly method (e.g. ffmpeg) and storage location | Engineering | Local disk, ignored by git |

## 12. Success criteria for v1

- A full Shorts run (idea → export) completes on real Magic Hour credits within the approved budget.
- Spend never exceeds the approved budget in any test or real run.
- Each run shows credits predicted, spent and saved (itemized by source, each with its formula), plus first-try success rate.
- Each run shows how many drafts were on-brief at the first try, and every flag says what was missing.
- Demo mode runs end to end with no keys.
- Every screen passes `/impeccable critique` and Playwright verification.
