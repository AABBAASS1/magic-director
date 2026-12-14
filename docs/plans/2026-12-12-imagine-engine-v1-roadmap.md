# Imagine Engine v1: Roadmap

**Spec:** `docs/specs/imagine-engine-v1.md` (V0.2). Executors read the spec and the phase plan together.

v1 is built in five phases, in this fixed order. Each phase ends with something you can run.
Each phase gets its own detailed plan in `docs/plans/` when it starts. Phase 1 is detailed now.
Phases 2–5 depend on facts we don't have yet (real API responses, real drafts, the TBD
thresholds and model ids), so their detailed plans are written at the start of each phase,
against the code Phase 1 produced. The interfaces they plug into are fixed below.

| Phase | Plan | Runnable result |
|---|---|---|
| 1 | `2026-12-12-phase-1-demo-slice.md` | `npm run dev`, no API keys: Idea → Plan + cost → Drafts → Final → Download in demo mode, with the hard cap enforced and the tally panel live |
| 2 | written at phase start | Same flow with **real plans** from OpenRouter (`DEMO_MODE=false`, `OPENROUTER_API_KEY` set), fake video |
| 3 | written at phase start | Same flow with **real Magic Hour renders** and real credit charges |
| 4 | written at phase start | Drafts are auto-checked for drift and frozen subjects; flagged shots regenerate alone |
| 5 | written at phase start | Prompt check + model suggestions, then 3 presets, 2-model comparison, YouTube Studio handoff + private upload |

## Interfaces fixed in Phase 1 that later phases implement or extend

| Interface (file) | Phase 1 implementation | Later |
|---|---|---|
| `Planner` protocol (`backend/app/planning/planner.py`): `route(idea: str) -> RouteResult`, `plan(idea: str, preset: str \| None) -> PlanResult` | `FakePlanner` | Phase 2: `OpenRouterPlanner`, wrapped by `ValidatingPlanner` (retry once, then fallback model). Phase 5 adds `prompt_variants(shot) -> list[str]` and `youtube_metadata(run) -> YouTubeMetadata` |
| `VideoProvider` protocol (`backend/app/providers/base.py`): `quote(job) -> int`, `submit(job) -> str`, `poll(provider_job_id) -> JobStatus`, `fetch(provider_job_id, dest: Path) -> Path` | `FakeVideoProvider` | Phase 3: `MagicHourProvider` (+ `account() -> AccountInfo`) |
| `SpendGate` (`backend/app/spend/gate.py`): the **only** caller of `VideoProvider.submit` | Validated-plan check + `BudgetLedger` | Unchanged. Every later paid call (rerolls, comparison, finals, lip sync) goes through it |
| `DraftCheck` hook in `RunService` (`backend/app/runs/service.py`): `checks: list[DraftCheck]`, each `check(shot, video_path) -> CheckResult` | Empty list | Phase 2: `OnBriefCheck` (vision model, shipped). Phase 4: `FrozenSubjectCheck` |
| Model catalog (`backend/app/catalog/catalog.json`) | Full rate table from Magic Hour docs | Phase 3: verified against the estimate endpoint. Phase 5: suggestions read it |

## Phase 2: real OpenRouter planner and the keep-on-idea loop

> The detailed plan is [`docs/plans/2026-12-14-phase-2-keep-on-idea.md`](2026-12-14-phase-2-keep-on-idea.md) (spec V0.6). It replaces the original outline: an OpenRouter planner behind one `LlmClient` seam with validate, retry, fallback and fail-with-zero-credits; an editable idea brief; one anchor image for a consistent subject; a vision on-brief check on every draft; per-shot feedback that rewrites one shot. Video stays on the fake provider.

## Phase 3: real Magic Hour provider (outline)

- `MagicHourProvider` over `httpx`: quote via Magic Hour's estimate endpoints, submit, poll, download; `account()` via `GET /v1/account` (tier + available credits).
- Tests use `httpx.MockTransport` with recorded response fixtures. One opt-in live smoke test (`pytest -m live`, skipped by default, needs `MAGIC_HOUR_LIVE_TEST=1`): one 3-second 480p clip on `ltx-2.5`, with a test budget of 100 credits.
- Failed generations: reservation released (Magic Hour doesn't charge for failures).
- Plan-tier → monthly allowance stays TBD; until then the user enters their monthly credits.
- Checkpoint: a real end-to-end Short within the approved budget.

## Phase 4: frozen-subject check (outline)

> Phase 2 ([`2026-12-14-phase-2-keep-on-idea.md`](2026-12-14-phase-2-keep-on-idea.md)) ships the vision on-brief check, which replaces the CLIP drift check. CLIP is removed from the roadmap: there is no `DriftCheck`, `CLIP_MODEL` or `DRIFT_THRESHOLD`.

- Frame sampling already exists (`backend/app/checks/frames.py`). `FrozenSubjectCheck`: mean absolute frame difference below `FROZEN_THRESHOLD`, as another `DraftCheck` next to `OnBriefCheck`.
- `FROZEN_THRESHOLD`: **TBD until real drafts**. Config only, with a placeholder value marked as such.
- A flagged shot only proposes a fix. Nothing re-renders without a user click (`max_auto_retries_per_shot = 0`, decided in Phase 2), and every render goes through `SpendGate`.
- Fixture clips: a static clip (must flag frozen) and a moving clip (must pass).
- Checkpoint: drafts show on-brief and frozen-subject results; flagged shots propose a fix and wait for the user.

## Phase 5: prompt check, model suggestions, presets, comparison, YouTube (outline, in this order)

1. **Prompt check + retry optimizer:** 2–3 variants per shot from the small-job model, scored by deterministic rules (subject / action / camera present, no conflicting motion, length range); the UI shows "rule score". Adds the **Prompt check** savings line: shows the count of prompt fixes and 0 credits until 10+ logged runs allow `(r_without − r_with) × Σ f_s`.
2. **Model suggestions and forecast cuts:** the planner proposes; code validates against the catalog and the user's plan tier; one-line reason; changing the model updates the forecast. Adds the **Model choice** savings line (`Σ (f_ref − f_chosen) × (1 + r)`, reference model per recipe in config and named in the formula) and, with the over-budget cuts, the **Dropped shots** line (`Σ_dropped f_s × (1 + r)`).
3. **Presets (3):** product demo UGC ad, talking-head explainer (lip sync), faceless storytelling Short with captions. Each one: schema-valid plan with the fake planner, and a forecast within its stated default budget. A preset may default to a **premium final model** (wider draft/final price gap, so "Drafts caught" can be positive); the Idea and Plan screens say so, with the model name and its forecast effect, and offer a cheaper model.
4. **2-model comparison** for one shot: cost shown and checked against the cap before running.
5. **Export:** YouTube metadata (small-job model, editable), Studio handoff, Google OAuth upload to the owner's channel as **private**.
