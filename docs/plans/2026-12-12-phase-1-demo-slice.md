# Phase 1: Demo-Mode Vertical Slice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** With no API keys, `npm run dev` gives a working Idea → Plan + cost → Drafts → Final → Download flow on fake providers, with the budget hard cap enforced in code and the tally panel showing predicted / spent / saved and the baseline formula.

**Architecture:** A FastAPI backend split by responsibility (catalog, budget, forecast, planning, providers, spend, runs, assembly, api) over SQLite via SQLModel. `SpendGate` is the only code allowed to call `VideoProvider.submit`. It refuses unvalidated plans and anything the `BudgetLedger` can't fit. A React (Vite + TypeScript) frontend polls one Run resource.

**Tech Stack:** Python 3.12, uv, FastAPI, SQLModel (SQLite), pydantic-settings, pytest, hypothesis, imageio-ffmpeg; React 18, Vite, TypeScript, react-router, vitest + Testing Library; root `npm run dev` via `concurrently`.

**Spec:** `docs/specs/imagine-engine-v1.md` (V0.4). Roadmap: `docs/plans/2026-12-12-imagine-engine-v1-roadmap.md`.

## Global Constraints

- The LLM only plans. No code path may call `VideoProvider.submit` except `SpendGate.submit`.
- Spend can never exceed the approved budget: `spent + reserved + quote ≤ budget` before every submit.
- Default budget per run: **2,500 credits**, editable on the Plan screen.
- Re-roll rate: **0.5** on drafts, labeled **"assumption"**. Replaced by the observed rate once **10+ runs** have finished.
- Savings are itemized by source (spec F5 "Savings by source"). Phase 1 ships **Drafts caught** only: estimate `(ceil(r × Σ f_s) − ceil(r × Σ d_s)) − Σ d_s` (rounded the same way as the forecast's re-rolls and baseline, so the lines sum exactly to `baseline − total`), actual `Σ (a_s − 1) × (f_s − d_s) − Σ d_s`. Labeled **estimate** before the run and **actual** after. Every line shows its formula. Never clamp negatives.
- **Per-shot draft policy (spec V0.4, F5):** `k = (1 + r) / r`; a shot drafts first only when `f_s > k × d_s` (and `r > 0`), else it renders directly at full quality. The decision lives in one function, `decide_draft()` (Task 5). Estimated savings can never go below zero (property test). Actual savings can (a drafted shot approved on its first draft is `−d_s`); never hide it.
- The fake plan is 3 shots, `ltx-2.5` 4 s / `wan-3.0` 4 s / `ltx-2.5` 4 s, 1080p final: shots 0 and 2 skip the draft (ratio exactly 3), shot 1 drafts (ratio 3.75). Forecast: drafts 192, re-rolls 384, finals 1,296, total 1,872, baseline 1,944, saved 72. A no-re-roll run spends 1,488 and shows actual −192; regenerating shot 1 once shows actual 336. Tests pin these numbers.
- Tests never call a paid API. Demo mode needs no keys.
- Servers bind `0.0.0.0`; ports come from `.env` (`BACKEND_PORT=8000`, `FRONTEND_PORT=5173`). No machine-specific absolute paths.
- Backend fully typed (`mypy --strict` clean on `app/`).
- UI follows `impeccable`; `/impeccable critique` and Playwright MCP verification before any screen is called done. Never copy Higgsfield's name, visuals or copy.

## Review Focus

1. **Provider charges more than its quote** → the ledger records the overrun, blocks all further spend on that run, and the tally shows it. Test: Task 3 `test_settle_above_quote_freezes_ledger`, Task 8 `test_overcharge_pauses_run`.
2. **Double-clicked Approve, or two Reject clicks at once** → no double spend, one set of draft jobs. Test: Task 10 `test_approve_is_idempotent`, Task 8 `test_concurrent_submits_never_exceed_budget`.
3. **Budget set to 0, negative, non-integer, or below credits already spent/reserved** → 422 with a message, nothing changes. Test: Task 11 `test_budget_validation`.
4. **Server restarts mid-draft** → reservations for jobs never submitted are released on startup, and the run can continue. Test: Task 8 `test_reconcile_releases_unsubmitted_reservations`.
5. **Empty, whitespace-only, or over-4,000-character idea** → 422, no planner call, no run created. Test: Task 11 `test_idea_validation`.

---

## File structure

```
package.json                      root: npm run setup / npm run dev (concurrently)
.env.example                      all variables (extended in Task 12)
backend/
  pyproject.toml
  app/__main__.py                 uvicorn entry, reads Settings host/port
  app/main.py                     create_app(settings) -> FastAPI
  app/config.py                   Settings (pydantic-settings, env file at repo root)
  app/db.py                       engine, init_db, get_session
  app/catalog/catalog.json        Magic Hour model rate table
  app/catalog/catalog.py          ModelSpec, Catalog, cost()
  app/budget/ledger.py            BudgetLedger (pure), BudgetExceeded, BudgetFrozen
  app/planning/schema.py          Shot, Plan, RouteResult, PlanResult
  app/planning/planner.py         Planner protocol
  app/planning/fake.py            FakePlanner
  app/forecast/forecast.py        forecast(), Forecast, reroll_rate_source()
  app/runs/models.py              Run, ShotRow, Job, BudgetChange tables + enums
  app/providers/base.py           VideoProvider protocol, JobSpec, JobStatus
  app/providers/fake.py           FakeVideoProvider (generates clips with ffmpeg)
  app/spend/gate.py               SpendGate
  app/assembly/assemble.py        assemble()
  app/runs/service.py             RunService
  app/runs/tally.py               tally()
  app/api/schemas.py              request/response models
  app/api/runs.py                 /api/runs routes
  tests/…                         mirrors app/
frontend/
  package.json, vite.config.ts, index.html, tsconfig.json
  src/main.tsx, src/App.tsx
  src/api/types.ts, src/api/client.ts
  src/hooks/useRun.ts
  src/components/TallyPanel.tsx
  src/screens/{Idea,Plan,Drafts,Final,Export}Screen.tsx
PRODUCT.md, DESIGN.md             from impeccable (Task 13)
```

---

### Task 1: Backend scaffold, settings, health endpoint

**Files:**
- Create: `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/main.py`, `backend/app/__main__.py`, `backend/app/db.py`
- Test: `backend/tests/test_health.py`, `backend/tests/conftest.py`
- Modify: `.gitignore` (add `data/`)

**Interfaces:**
- Produces: `Settings` fields `host: str = "0.0.0.0"`, `backend_port: int = 8000`, `frontend_port: int = 5173`, `demo_mode: bool = True`, `database_url: str` (default `sqlite:///<repo>/data/imagine.db`), `media_dir: Path` (default `<repo>/data/media`), `default_budget: int = 2500`, `reroll_rate: float = 0.5`, `reroll_min_runs: int = 10`, `default_final_resolution: str = "1080p"`. `env_file` = repo-root `.env`, resolved from `config.py`'s location.
- Produces: `create_app(settings: Settings) -> FastAPI`; `init_db(engine) -> None`; `get_session` dependency.
- Produces: `conftest.py` fixtures `settings` (tmp_path DB + media dir), `client` (TestClient on `create_app(settings)`).

- [ ] **Step 1: `uv init` the backend.** Python `>=3.12`; deps `fastapi`, `uvicorn[standard]`, `sqlmodel`, `pydantic-settings`, `imageio-ffmpeg`; dev deps `pytest`, `hypothesis`, `httpx`, `mypy`.
- [ ] **Step 2: Write the failing test.** `test_health_reports_demo_mode`: `GET /api/health` → 200, `{"status": "ok", "demo_mode": true}`.
- [ ] **Step 3: Run it.** `cd backend && uv run pytest tests/test_health.py -v`. Expected: FAIL (no module `app.main`).
- [ ] **Step 4: Implement `Settings`, `create_app`, `init_db`, `get_session`, and `__main__`** (`uvicorn.run(create_app(settings), host=settings.host, port=settings.backend_port)`). `create_app` creates `media_dir` and the DB parent dir.
- [ ] **Step 5: Run the tests and `uv run mypy --strict app`.** Expected: PASS, no mypy errors.
- [ ] **Step 6: Commit.** `git commit -m "Backend scaffold with settings and health endpoint"`

### Task 2: Model catalog

**Files:**
- Create: `backend/app/catalog/catalog.json`, `backend/app/catalog/catalog.py`
- Test: `backend/tests/catalog/test_catalog.py`

**Interfaces:**
- Produces: `ModelSpec(id: str, rates: dict[str, int], durations: list[int] | DurationRange, audio_extra: dict[str, int], free_plan: bool)`; `Catalog.load(path: Path | None = None) -> Catalog`; `Catalog.get(model_id: str) -> ModelSpec` (raises `UnknownModel`); `Catalog.cost(model_id: str, resolution: str, seconds: int) -> int`; `Catalog.lowest_resolution(model_id: str) -> str`.
- `catalog.json` holds all 15 video models from the Magic Hour models page (`ltx-2.5` … `seedance-2.5`) with credits/sec per resolution, allowed durations, audio extras, and `free_plan: true` only for `ltx-2.5`, `minimax-h3`, `wan-2.2`. Include `"source": "https://docs.magichour.ai/api-reference/models", "retrieved": "2026-12-12"`.

- [ ] **Step 1: Write the failing tests.**
  - `test_cost_ltx_480p_5s` → `cost("ltx-2.5", "480p", 5) == 120`
  - `test_cost_ltx_1080p_5s` → `== 360`
  - `test_lowest_resolution_kling_26_is_720p`
  - `test_unsupported_resolution_raises` (`cost("kling-2.6", "480p", 5)` raises `ValueError`)
  - `test_unsupported_duration_raises` (`cost("kling-2.6", "720p", 7)` raises `ValueError`; allowed are 5 and 10)
  - `test_unknown_model_raises`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `Catalog`.** cost = rate × seconds. Audio extras are not applied in Phase 1.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add Magic Hour model catalog with cost lookup"`

### Task 3: Budget ledger (pure domain)

**Files:**
- Create: `backend/app/budget/ledger.py`
- Test: `backend/tests/budget/test_ledger.py`

**Interfaces:**
- Produces: `class BudgetLedger(budget: int, spent: int = 0, reserved: dict[str, int] | None = None, overrun: int = 0)`, with properties `reserved_total: int`, `available: int` (= budget − spent − reserved_total, never below 0), `frozen: bool` (= overrun > 0). Methods:
  - `reserve(job_id: str, amount: int) -> None`: raises `ValueError` if amount ≤ 0 or job_id already reserved; `BudgetFrozen` if frozen; `BudgetExceeded(needed=amount, available=self.available)` if amount > available.
  - `settle(job_id: str, charged: int) -> None`: removes the reservation, `spent += charged`, and if charged > reserved amount, `overrun += charged − reserved amount`.
  - `release(job_id: str) -> None`: removes the reservation without spending.
  - `set_budget(new_budget: int) -> None`: raises `ValueError` if new_budget < spent + reserved_total or < 1.

- [ ] **Step 1: Write the failing tests.**
  - `test_reserve_within_budget` (budget 2500, reserve 2160 → available 340)
  - `test_reserve_exact_fit_allowed` (budget 100, reserve 100 → available 0)
  - `test_reserve_over_budget_raises` (budget 100, reserve 101 → `BudgetExceeded(needed=101, available=100)`)
  - `test_release_returns_credits`
  - `test_settle_moves_reserved_to_spent`
  - `test_settle_above_quote_freezes_ledger` (reserve 100, settle 130 → overrun 30, frozen, next `reserve(…, 1)` raises `BudgetFrozen`)
  - `test_set_budget_below_committed_raises`
  - `test_duplicate_job_id_raises`
  - **Property test** `test_never_exceeds_budget` (hypothesis): random budget 1–10,000 and a random sequence of reserve/settle(charged ≤ reserved)/release ops, skipping ops that raise. After every op, `spent + reserved_total ≤ budget`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `BudgetLedger`.**
- [ ] **Step 4: Run them.** Expected: PASS, with hypothesis running ≥ 500 examples (`@settings(max_examples=500)`).
- [ ] **Step 5: Commit.** `git commit -m "Add budget ledger with property-tested hard cap"`

### Task 4: Plan schema and FakePlanner

**Files:**
- Create: `backend/app/planning/schema.py`, `backend/app/planning/planner.py`, `backend/app/planning/fake.py`
- Test: `backend/tests/planning/test_fake_planner.py`, `backend/tests/planning/test_schema.py`

**Interfaces:**
- Produces (pydantic, `extra="forbid"`):
  - `Shot(index: int ≥ 0, description: str 1–500 chars, prompt: str 1–1000 chars, model: str, seconds: int 1–60, model_reason: str)`
  - `Plan(title: str 1–120 chars, shots: list[Shot] 1–12 items)`, with a validator that requires indices `0..n-1` in order
  - `RouteResult(recipe: Literal["shorts_ugc"] | None, suggestion: str | None)`: `recipe=None` means coming soon, and then `suggestion` is required
  - `PlanResult(plan: Plan, model_used: str, tokens_in: int, tokens_out: int, cost_usd: float)`
- Produces: `class Planner(Protocol)`: `route(idea: str) -> RouteResult`; `plan(idea: str, preset: str | None) -> PlanResult`.
- Produces: `FakePlanner`. `route`: if the idea (case-insensitive) contains any of `documentary`, `feature film`, `episode`, `minutes`, `hour-long`, `podcast`, it returns `RouteResult(recipe=None, suggestion=f"A 30-second Short teaser: {idea}")`; otherwise `recipe="shorts_ugc"`. `plan`: always 3 shots of 4 s each: shot 0 `ltx-2.5` (hook), shot 1 `wan-3.0` (product in action), shot 2 `ltx-2.5` (call to action); prompts derived from the idea; title = the first 60 chars of the idea; `model_used="fake"`, tokens 0, cost 0.0.

- [ ] **Step 1: Write the failing tests.** `test_routes_short_idea`, `test_routes_long_form_to_coming_soon_with_suggestion`, `test_fake_plan_is_valid_and_deterministic` (same idea → equal plans; 3 shots; models `ltx-2.5`, `wan-3.0`, `ltx-2.5`; total 12 s), `test_plan_rejects_bad_indices`, `test_plan_rejects_extra_fields`, `test_plan_rejects_zero_shots`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the schema, the protocol, and `FakePlanner`.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add plan schema, planner protocol and fake planner"`

### Task 5: Forecast, baseline, and re-roll rate

**Files:**
- Create: `backend/app/forecast/forecast.py`
- Test: `backend/tests/forecast/test_forecast.py`

**Files (added):** `backend/app/forecast/draft_policy.py`, test `backend/tests/forecast/test_draft_policy.py`

**Interfaces:**
- Consumes: `Catalog.cost`, `Catalog.lowest_resolution`, `Shot`.
- Produces: `DraftDecision(policy: Literal["draft","direct"], reason: str)` and `decide_draft(draft_cost: int, full_cost: int, reroll_rate: float) -> DraftDecision` in `draft_policy.py`. This is the **only** place the draft/skip decision is made. With `k = (1 + r) / r` rounded **up** to 2 decimals (exact Fractions; rounding down would let a slightly unprofitable shot draft):
  - `r <= 0` → `direct`, reason `"Skip draft: no re-rolls expected, so a draft can't pay off"`
  - `full_cost > k × draft_cost` → `draft`, reason `f"Draft first: full quality ({full:,}) costs more than {k:g}× the draft ({draft:,})"`
  - otherwise → `direct`, reason `f"Skip draft: full quality ({full:,}) costs at most {k:g}× the draft ({draft:,}), so a draft can't pay off"`
- Produces: `SavingsLine(source: Literal["drafts_caught","prompt_check","model_choice","dropped_shots"], credits: int, basis: Literal["estimate","actual"], formula: str, note: str | None)`; `drafts_caught(drafted: list[tuple[int, int, int]], direct_full: list[int], reroll_rate: float | None) -> SavingsLine`. `drafted` holds `(draft_cost, full_cost, attempts)` per drafted shot; `direct_full` holds the full cost of each skipped shot. `reroll_rate` given → estimate, with `a = ceil(r × (Σ drafted full + Σ direct_full)) − ceil(r × (Σ drafted draft + Σ direct_full))`; `None` → actual, with `a = Σ (attempts − 1) × (full − draft)` over drafted shots. In both, `b = Σ drafted draft` and `x = a − b`. Formula strings, exactly:
  - estimate: `f"drafts caught ≈ {r:.2f} × Σ(full − draft) − Σ draft, over drafted shots = {a:,} − {b:,} = {x:,}"`
  - actual: `f"drafts caught = Σ re-rolls × (full − draft) − Σ draft, over drafted shots = {a:,} − {b:,} = {x:,}"`
- Produces: `ShotForecast(index: int, draft: int, final: int, policy: Literal["draft","direct"], reason: str)` (`draft` is 0 for a direct shot); `Forecast(drafts: int, rerolls: int, finals: int, total: int, baseline: int, savings: list[SavingsLine], saved: int, reroll_rate: float, reroll_source: str, final_resolution: str, shots: list[ShotForecast])`. `saved = Σ savings.credits`.
- Produces: `forecast(shots: list[Shot], catalog: Catalog, final_resolution: str, reroll_rate: float, reroll_source: str) -> Forecast`. Per shot: d = cost at `lowest_resolution(model)`, f = cost at `final_resolution`, decision = `decide_draft(d, f, r)`. `drafts = Σ d` over drafted shots; `finals = Σ f` over all shots; `rerolls = ceil(r × (drafts + Σ f over direct shots))` (a skipped shot re-rolls at full price); `total = drafts + rerolls + finals`; `baseline = finals + ceil(finals × r)`; `savings = [drafts_caught(..., r)]`; `saved` must equal `baseline − total` (asserted in tests).
- Produces: `reroll_rate_source(session: Session, assumed: float, min_runs: int) -> tuple[float, str]`. With fewer than `min_runs` runs in `FINAL_READY`, returns `(assumed, "assumption")`. Otherwise it returns `(Σ(draft_attempts − 1) / Σ shots, f"observed ({n} runs)")` over those runs. This depends on Task 6 tables, so write the function and its test in Task 6's Step 5.

- [ ] **Step 1: Write the failing tests** (FakePlanner plan: `ltx-2.5` 4 s, `wan-3.0` 4 s, `ltx-2.5` 4 s, final 1080p, r = 0.5):
  - `test_ratio_exactly_k_skips_draft` (`decide_draft(96, 288, 0.5)` → direct, reason `"Skip draft: full quality (288) costs at most 3× the draft (96), so a draft can't pay off"`)
  - `test_wide_ratio_drafts` (`decide_draft(192, 720, 0.5)` → draft, reason `"Draft first: full quality (720) costs more than 3× the draft (192)"`)
  - `test_higher_reroll_rate_lowers_threshold` (`decide_draft(120, 360, 1.0)` → draft, k = 2; `decide_draft(120, 360, 0.3)` → direct, reason contains `"4.34×"`)
  - `test_zero_reroll_rate_skips` (`decide_draft(1, 1000, 0.0)` → direct)
  - `test_forecast_fake_plan_1080p` → policies `["direct","draft","direct"]`, drafts 192, rerolls 384, finals 1296, total 1872, baseline 1944, saved 72; savings line formula `"drafts caught ≈ 0.50 × Σ(full − draft) − Σ draft, over drafted shots = 264 − 192 = 72"`, basis "estimate"
  - `test_forecast_fake_plan_720p` → all direct, drafts 0, rerolls 384, finals 768, total 1152, baseline 1152, saved 0
  - `test_drafts_caught_actual` (`direct_full=[]`; 4 drafted shots of (120, 360, a): a = 1,1,1,1 → −480; a = 1,2,1,1 → −240; a = 1,3,2,1 → 240)
  - `test_wide_price_gap_saves` (one 5 s `wan-3.0` shot, draft 240 / full 900, r 0.5 → drafted, saved 90)
  - `test_estimated_savings_never_negative` (hypothesis, ≥ 500 examples: random 1–12 shots, random catalog model, a duration that model allows, a final resolution it supports, r in (0, 1] → every line ≥ 0 and `saved == baseline − total`)
  - `test_forecast_rounds_rerolls_up` (one 1 s `ltx-2.5` shot at 1080p: r = 0.5 → direct, drafts 0, rerolls 36; r = 0.3 → rerolls 22, since ceil(21.6))
  - `test_actual_can_be_negative` (`drafts_caught([(192, 720, 1)], [288, 288], None).credits == −192`)
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `forecast`.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add credit forecast with itemized savings"`

### Task 6: Persistence models

**Files:**
- Create: `backend/app/runs/models.py`
- Modify: `backend/app/db.py` (import the models so `init_db` creates the tables), `backend/app/forecast/forecast.py` (add `reroll_rate_source`)
- Test: `backend/tests/runs/test_models.py`, `backend/tests/forecast/test_reroll_source.py`

**Interfaces:**
- Produces enums:
  - `RunStatus`: `COMING_SOON, PLANNED, DRAFTING, DRAFTS_READY, FINALIZING, FINAL_READY, PAUSED_BUDGET, FAILED`
  - `ShotStatus`: `PENDING, DRAFTING, DRAFT_READY, APPROVED, REJECTED, FINALIZING, FINAL_READY, FAILED`
  - `JobKind`: `DRAFT, FINAL`
  - `JobState`: `RESERVED, SUBMITTED, SUCCEEDED, FAILED`
- Produces tables (UUID string ids, `created_at`):
  - `Run(id, idea, preset: str|None, status, coming_soon_suggestion: str|None, plan_json: str|None, plan_validated_at: datetime|None, budget: int, final_resolution: str, reroll_rate: float, reroll_source: str, forecast_json: str|None, overrun: int = 0, pause_needed: int|None, pause_reason: str|None, video_path: str|None, approved_at: datetime|None)`
  - `ShotRow(id, run_id, index, description, prompt, model, seconds, status, policy: str = "draft", policy_reason: str = "", draft_attempts: int = 0, draft_job_id: str|None, final_job_id: str|None)`. `draft_attempts` counts every review render (a draft, or the full render of a skipped shot).
  - `Job(id, run_id, shot_id, kind, model, resolution, seconds, prompt, quote: int, charged: int|None, state, provider_job_id: str|None, video_path: str|None, error: str|None)`
  - `BudgetChange(id, run_id, old_budget, new_budget, reason)`

- [ ] **Step 1: Write the failing tests.** `test_tables_round_trip` (insert a Run + ShotRow + Job, read them back); `test_reroll_source_assumption_below_min_runs` (9 finished runs → `(0.5, "assumption")`); `test_reroll_source_observed_at_min_runs` (10 finished runs, 4 shots each, 8 extra draft attempts in total → `(0.2, "observed (10 runs)")`).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the models and `reroll_rate_source`.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add run, shot, job and budget-change tables"`

### Task 7: VideoProvider protocol and FakeVideoProvider

**Files:**
- Create: `backend/app/providers/base.py`, `backend/app/providers/fake.py`
- Test: `backend/tests/providers/test_fake_provider.py`

**Interfaces:**
- Produces: `JobSpec(shot_id: str, kind: JobKind, model: str, resolution: str, seconds: int, prompt: str)`; `JobStatus(state: Literal["queued","running","succeeded","failed"], credits_charged: int | None, error: str | None)`.
- Produces: `class VideoProvider(Protocol)`: `quote(spec: JobSpec) -> int`; `submit(spec: JobSpec) -> str`; `poll(provider_job_id: str) -> JobStatus`; `fetch(provider_job_id: str, dest: Path) -> Path`.
- Produces: `FakeVideoProvider(catalog: Catalog, *, fail_next: int = 0, overcharge_next: int = 0)`. `quote` = `catalog.cost(...)`. `submit` returns `"fake-<uuid>"` and stores the spec. `poll` returns succeeded right away with `credits_charged = quote + overcharge` (or failed while `fail_next > 0`, decrementing it). `fetch` writes a vertical H.264 MP4 at the spec's resolution and length with the bundled ffmpeg from `imageio_ffmpeg.get_ffmpeg_exe()`. The pattern is picked by `hash(shot_id) % 4` from `testsrc2, smptebars, rgbtestsrc, mandelbrot` (no `drawtext`, so no font dependency). Sizes: 480p → 480×854, 720p → 720×1280, 1080p → 1080×1920; 24 fps.

- [ ] **Step 1: Write the failing tests.** `test_quote_matches_catalog`, `test_poll_succeeds_with_quote_charge`, `test_fail_next_fails_once_then_succeeds`, `test_overcharge_next_charges_more`, `test_fetch_writes_mp4_with_expected_duration` (2 s 480p → file exists; `imageio_ffmpeg.count_frames_and_secs` gives ≈2.0 s ± 0.1).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the protocol and `FakeVideoProvider`.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add video provider protocol and ffmpeg-backed fake provider"`

### Task 8: SpendGate

**Files:**
- Create: `backend/app/spend/gate.py`
- Test: `backend/tests/spend/test_gate.py`

**Interfaces:**
- Consumes: `BudgetLedger`, `VideoProvider`, `Run`, `Job`, `JobSpec`.
- Produces: exceptions `UnvalidatedPlan`, plus re-exported `BudgetExceeded` and `BudgetFrozen`.
- Produces: `class SpendGate(provider: VideoProvider)`:
  - `ledger_for(session: Session, run: Run) -> BudgetLedger`: rebuilt from the run's Jobs. RESERVED/SUBMITTED → reserved at their quote; SUCCEEDED → spent at `charged`; overrun from `run.overrun`.
  - `submit(session: Session, run: Run, spec: JobSpec) -> Job`: raises `UnvalidatedPlan` if `run.plan_validated_at is None` (provider untouched). Under a per-run `threading.Lock` it quotes, reserves (the `Job` row is persisted as RESERVED before calling the provider), calls `provider.submit`, then marks the job SUBMITTED with its `provider_job_id`. On a provider exception it marks the job FAILED, which releases it, and re-raises.
  - `complete(session: Session, job: Job, media_dir: Path) -> Job`: polls. On succeeded it fetches to `media_dir/<run_id>/<job_id>.mp4`, sets `charged` (provider value, or quote if None) and marks SUCCEEDED. If charged > quote it adds the difference to `run.overrun`. On failed it marks FAILED with no charge.
  - `reconcile(session: Session) -> int`: marks every RESERVED job with no `provider_job_id` as FAILED (`error="released on startup"`) and returns the count. It is called from `create_app` startup.

- [ ] **Step 1: Write the failing tests.**
  - `test_unvalidated_plan_never_reaches_provider` (spy provider; `submit` raises `UnvalidatedPlan`; spy `submit` call count 0)
  - `test_submit_within_budget_reserves_quote`
  - `test_submit_over_budget_raises_and_provider_untouched`
  - `test_provider_error_releases_reservation`
  - `test_complete_settles_charge`
  - `test_overcharge_pauses_run` (overcharge_next = 30 → `run.overrun == 30`, next submit raises `BudgetFrozen`)
  - `test_concurrent_submits_never_exceed_budget` (budget 500, 10 threads each submitting a 120-credit job → exactly 4 succeed, 6 raise `BudgetExceeded`, reserved total 480)
  - `test_reconcile_releases_unsubmitted_reservations`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `SpendGate`** and call `reconcile` on app startup.
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add SpendGate: validated plans and hard cap guard every submit"`

### Task 9: Assembly

**Files:**
- Create: `backend/app/assembly/assemble.py`
- Test: `backend/tests/assembly/test_assemble.py`

**Interfaces:**
- Produces: `assemble(clips: list[Path], dest: Path, resolution: str) -> Path`. It uses the ffmpeg concat filter with every input scaled and padded to the vertical size for `resolution`, H.264 + yuv420p, `+faststart`. It raises `ValueError` on an empty list.

- [ ] **Step 1: Write the failing tests.** `test_assembles_two_clips_into_one` (two 1 s clips from `FakeVideoProvider.fetch` at different resolutions → output ≈2.0 s ± 0.15 at 1080×1920), `test_empty_list_raises`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `assemble`.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add clip assembly into a vertical MP4"`

### Task 10: RunService and tally

**Files:**
- Create: `backend/app/runs/service.py`, `backend/app/runs/tally.py`
- Test: `backend/tests/runs/test_service.py`, `backend/tests/runs/test_tally.py`

**Interfaces:**
- Consumes: `Planner`, `Catalog`, `forecast`, `reroll_rate_source`, `SpendGate`, `assemble`, `Settings`.
- Produces: `Tally(predicted: int, spent: int, reserved: int, remaining: int, baseline: int, baseline_formula: str, savings: list[SavingsLine], saved: int, basis: Literal["estimate","actual"], reroll_rate: float, reroll_source: str, overrun: int)`, and `tally(session: Session, run: Run, gate: SpendGate) -> Tally`. Basis is `"actual"` once the run is FINAL_READY (savings from `drafts_caught(..., None)` using real attempts); otherwise `"estimate"` (the forecast's lines). `saved = Σ savings.credits`. `baseline_formula` is exactly `f"baseline = Σ full-quality cost × (1 + {rate:.2f}) = {baseline:,}"`.
- Produces: `class RunService(session, planner, catalog, gate, settings, checks: list[DraftCheck] = [])`, with `DraftCheck` as a Protocol `check(shot: ShotRow, video: Path) -> CheckResult` (`CheckResult(flagged: bool, label: str, score: float | None)`). The list is empty in Phase 1. Methods:
  - `create_run(idea: str, preset: str | None) -> Run`: routes. Coming soon → status COMING_SOON with a suggestion and no plan. Otherwise it plans, validates with `Plan.model_validate`, sets `plan_validated_at`, creates ShotRows (with `policy` and `policy_reason` copied from the forecast), and stores the forecast with `budget = settings.default_budget` and `final_resolution = settings.default_final_resolution` (status PLANNED).
  - `update_plan_settings(run_id, budget: int | None, final_resolution: str | None) -> Run`: only in PLANNED; recomputes the forecast and re-copies each shot's policy; logs a `BudgetChange` when the budget changes.
  - `approve(run_id) -> Run`: PLANNED → DRAFTING and sets `approved_at`. Idempotent: calling it again on a non-PLANNED run returns the run unchanged.
  - `render_drafts(run_id) -> None`: for each PENDING/REJECTED shot (a FAILED shot waits for the user's Regenerate), submits and completes its review render: a DRAFT job at `lowest_resolution(model)` when `policy == "draft"`, or a FINAL job at `run.final_resolution` when `policy == "direct"` (that job is also stored as `final_job_id`). Increments `draft_attempts` and runs `checks`. A provider failure marks that shot FAILED and continues with the others. On `BudgetExceeded`/`BudgetFrozen` it sets PAUSED_BUDGET with `pause_needed` and `pause_reason` and stops. When no shot is PENDING, DRAFTING or REJECTED, the run becomes DRAFTS_READY (a FAILED shot shows for Regenerate; finalize still needs every shot APPROVED).
  - `approve_shot(run_id, shot_id) -> Run`; `reject_shot(run_id, shot_id) -> Run` (allowed from DRAFT_READY or FAILED; shot → REJECTED, run → DRAFTING; the caller schedules `render_drafts`). The run becomes DRAFTS_READY when no shot is PENDING/DRAFTING/REJECTED.
  - `raise_budget(run_id, new_budget: int, confirm: bool) -> Run`: requires `confirm=True` and `ledger.set_budget` rules; logs a `BudgetChange`. If PAUSED_BUDGET, it returns to the status the pause interrupted (DRAFTING or FINALIZING).
  - `finalize(run_id) -> Run`: requires every shot APPROVED. DRAFTS_READY → FINALIZING.
  - `render_finals(run_id) -> None`: a FINAL job per APPROVED `draft`-policy shot at `run.final_resolution` through the gate (same pause rule). `direct` shots reuse their approved full render. A failed final is retried **once, for that shot only** (spec F9), through the gate; a second failure marks the shot and run FAILED. Then `assemble` every shot's final video in index order into `media_dir/<run_id>/final.mp4`, then FINAL_READY.

- [ ] **Step 1: Write the failing tests** (FakePlanner + FakeVideoProvider, tmp DB):
  - `test_create_run_plans_and_forecasts` (PLANNED, 3 shots, policies direct/draft/direct, forecast total 1872, budget 2500)
  - `test_create_run_coming_soon` (COMING_SOON, suggestion set, no shots, `plan_validated_at` None)
  - `test_approve_is_idempotent` (approve twice + render_drafts → exactly 3 review jobs: 1 DRAFT, 2 FINAL)
  - `test_full_demo_flow` (approve → render_drafts → approve all → finalize → render_finals → FINAL_READY, video exists, render_finals created exactly 1 FINAL job (shot 1), spent 1488, tally saved −192 with basis "actual": the known no-re-roll case)
  - `test_reject_regenerates_only_that_shot` (reject shot 1 → one new DRAFT job; others untouched; `draft_attempts` 2 on that shot; rejecting shot 0 instead → one new FINAL job at 1080p)
  - `test_budget_too_small_pauses_and_resume_after_raise` (budget 300 → shot 0's direct render (288) fits, shot 1's draft needs 192 > 12 → PAUSED_BUDGET with pause_needed 192; `raise_budget(…, 2500, confirm=True)` → DRAFTING; render_drafts completes)
  - `test_final_failure_retries_only_that_shot` (`fail_next=1` set before render_finals → FINAL_READY; shot 1 has 2 FINAL jobs from render_finals, one FAILED with no charge; no new jobs for shots 0 and 2; spent 1488)
  - `test_raise_budget_requires_confirm`
  - `test_tally_formula_strings` (baseline `"baseline = Σ full-quality cost × (1 + 0.50) = 1,944"`; after rejecting shot 1 once and finishing, actual line `"drafts caught = Σ re-rolls × (full − draft) − Σ draft, over drafted shots = 528 − 192 = 336"`)
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement `RunService` and `tally`.**
- [ ] **Step 4: Run them, then the whole suite and mypy.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add run service orchestrating plan, drafts, finals and tally"`

### Task 11: HTTP API

**Files:**
- Create: `backend/app/api/schemas.py`, `backend/app/api/runs.py`
- Modify: `backend/app/main.py` (mount the router; mount `media_dir` as static at `/api/media`; build `FakePlanner` + `FakeVideoProvider` when `demo_mode`; outside demo mode Phase 1 raises at startup with "Real providers arrive in Phase 2/3")
- Test: `backend/tests/api/test_runs_api.py`

**Interfaces:**
- Produces request models: `CreateRun(idea: str stripped, 1–4000 chars, preset: str | None)`, `PlanSettings(budget: int ≥ 1 | None, final_resolution: Literal["480p","720p","1080p"] | None)`, `RaiseBudget(budget: int ≥ 1, confirm: bool)`.
- Produces `RunOut`: `id, status, idea, coming_soon_suggestion, budget, final_resolution, forecast: Forecast | None, tally: Tally | None, shots: list[ShotOut], pause: {needed: int, reason: str} | None, video_url: str | None, demo_mode: bool`. `ShotOut`: `id, index, description, prompt, model, model_reason, seconds, status, policy, policy_reason, draft_attempts, draft_url: str | None, final_url: str | None` (`draft_url` is the latest review render, draft or direct).
- Routes (all under `/api`):
  - `POST /runs` → 201 RunOut
  - `GET /runs/{id}`
  - `PATCH /runs/{id}/plan` (PlanSettings)
  - `POST /runs/{id}/approve` → 202, schedules `render_drafts`
  - `POST /runs/{id}/shots/{shot_id}/approve`
  - `POST /runs/{id}/shots/{shot_id}/reject` → 202, schedules `render_drafts`
  - `POST /runs/{id}/budget` (RaiseBudget) → schedules the interrupted render
  - `POST /runs/{id}/finalize` → 202, schedules `render_finals`
  - `GET /runs/{id}/video` → `video/mp4` with `Content-Disposition: attachment; filename="imagine-engine-<id8>.mp4"`
  - Wrong-state calls → 409 with `{"detail": "<what state is required>"}`. Unknown id → 404.

- [ ] **Step 1: Write the failing tests.**
  - `test_idea_validation` (`""`, `"   "`, 4001 chars → 422; the planner spy is never called; no Run rows)
  - `test_budget_validation` (0, −5, 12.5, `"abc"` → 422; a budget below committed credits → 422 with a message)
  - `test_coming_soon_flow`
  - `test_end_to_end_demo_download` (create → approve → poll GET until DRAFTS_READY → approve 3 shots → finalize → poll until FINAL_READY → GET video returns 200 `video/mp4` with a non-empty body; `tally.spent ≤ budget`)
  - `test_wrong_state_returns_409` (finalize before drafts)
  - `test_unknown_run_404`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the schemas and routes** (FastAPI `BackgroundTasks` for the render calls; each task opens its own session).
- [ ] **Step 4: Run the suite and mypy.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add runs HTTP API with demo-mode providers"`

### Task 12: Portable dev runner

**Files:**
- Create: `package.json` (root)
- Modify: `.env.example`, `README.md` (Setup / Run sections)

**Interfaces:**
- Root scripts:
  - `setup`: `uv sync --project backend && npm --prefix frontend install`
  - `dev`: `concurrently -n api,web "npm:dev:api" "npm:dev:web"`
  - `dev:api`: `cd backend && uv run python -m app`
  - `dev:web`: `npm --prefix frontend run dev`
  - `test`: `cd backend && uv run pytest && cd .. && npm --prefix frontend test -- --run`
- `.env.example` adds, with comments: `HOST=0.0.0.0`, `BACKEND_PORT=8000`, `FRONTEND_PORT=5173`, `DEMO_MODE=true`, `DEFAULT_BUDGET=2500`, `REROLL_RATE=0.5`, `REROLL_MIN_RUNS=10`, `DEFAULT_FINAL_RESOLUTION=1080p`, `DATABASE_URL=` (blank = `data/imagine.db`), `MEDIA_DIR=` (blank = `data/media`), plus placeholders for Phase 2 (`PLANNER_MODEL=`, `SMALL_JOB_MODEL=`, `FALLBACK_MODEL=`, marked TBD).
- README: prerequisites (Python 3.12 via uv, Node 20+; ffmpeg is bundled through imageio-ffmpeg), `cp .env.example .env`, `npm install`, `npm run setup`, `npm run dev`, open `http://<machine-ip>:5173`, `npm test`. Note that scripts are sent to OpenRouter once Phase 2 lands.

- [ ] **Step 1: Write the files.** (The frontend doesn't exist yet. `dev:web` is exercised in Task 14.)
- [ ] **Step 2: Verify the backend half.** Run: `npm install && npm run dev:api`, then `curl http://localhost:8000/api/health`. Expected: `{"status":"ok","demo_mode":true}`. Also check from another machine on the LAN, or with `curl http://<lan-ip>:8000/api/health`.
- [ ] **Step 3: Commit.** `git commit -m "Add one-command dev runner, env example and run steps"`

### Task 13: Visual direction with impeccable

**Files:**
- Create: `PRODUCT.md`, `DESIGN.md` (and whatever `.impeccable/` artifacts the skill writes)

- [ ] **Step 1:** Run `/impeccable init` from the repo root. Product truth comes from the spec. Mode for these screens is **Operate**. Record the binding constraints: no Higgsfield name, visuals or copy; must not look AI-generated; the tally panel is the hero element on every screen.
- [ ] **Step 2:** Run `/impeccable shape` for the 5-screen flow plus the tally panel, then `new-work` to set the visual world and write `DESIGN.md` (type, color, spacing, components). The user approves the direction before Task 14.
- [ ] **Step 3: Commit.** `git commit -m "Add PRODUCT.md and DESIGN.md for Imagine Engine UI"`

### Task 14: Frontend scaffold, API client, TallyPanel

**Files:**
- Create: `frontend/` (Vite React-TS), `frontend/vite.config.ts`, `frontend/src/api/types.ts`, `frontend/src/api/client.ts`, `frontend/src/hooks/useRun.ts`, `frontend/src/components/TallyPanel.tsx`, `frontend/src/App.tsx`
- Test: `frontend/src/components/TallyPanel.test.tsx`, `frontend/src/hooks/useRun.test.ts`

**Interfaces:**
- `vite.config.ts`: `loadEnv` from the repo root (`envDir: ".."`); `server.host = "0.0.0.0"`, `server.port = FRONTEND_PORT`; proxy `/api` → `http://127.0.0.1:${BACKEND_PORT}`.
- `types.ts` mirrors `RunOut`, `ShotOut`, `Forecast`, and `Tally` from Task 11 exactly (snake_case field names kept).
- `client.ts`: `createRun(idea, preset?)`, `getRun(id)`, `updatePlan(id, {budget?, final_resolution?})`, `approveRun(id)`, `approveShot(id, shotId)`, `rejectShot(id, shotId)`, `raiseBudget(id, budget, confirm)`, `finalizeRun(id)`, `videoUrl(id)`. A non-2xx response throws `ApiError(status, detail)`.
- `useRun(id)`: fetches, then polls every 1,000 ms while status is `DRAFTING` or `FINALIZING`; stops otherwise; returns `{run, error, refresh}`.
- Routes: `/` Idea, `/runs/:id/plan`, `/runs/:id/drafts`, `/runs/:id/final`, `/runs/:id/export`.
- `TallyPanel({tally, budget, monthlyCredits?})` shows predicted, spent, saved, and remaining; one row per savings line with its source name ("Drafts caught", "Prompt check", "Model choice", "Dropped shots"), credits, an **estimate**/**actual** label, and its formula verbatim (only the lines present in `tally.savings`); the baseline formula verbatim; the re-roll rate with its source label ("assumption" or "observed (N runs)"); budget as a % of `monthlyCredits` when set (`Math.round(budget / monthlyCredits * 100)`); an overrun warning when `overrun > 0`.

- [ ] **Step 1: Write the failing tests.** `renders each savings line with formula verbatim`, `labels values as estimate before the run and actual after`, `labels reroll rate as assumption`, `shows negative saved with a minus sign` (−240 → "−240"), `shows budget as percent of monthly credits` (2500 / 10000 → "25%"), `hides percent when monthly credits unset`, `polls while DRAFTING and stops at DRAFTS_READY` (fake timers).
- [ ] **Step 2: Run them.** `npm --prefix frontend test -- --run`. Expected: FAIL.
- [ ] **Step 3: Implement** following `DESIGN.md`.
- [ ] **Step 4: Run them; then run `npm run dev` and load `/`.** Expected: tests PASS; the app shell loads; the `/api` proxy works (health shows in the console or a footer "Demo mode" badge).
- [ ] **Step 5: Commit.** `git commit -m "Add frontend scaffold, API client, polling hook and tally panel"`

### Task 15: Idea screen and Plan + cost screen

**Files:**
- Create: `frontend/src/screens/IdeaScreen.tsx`, `frontend/src/screens/PlanScreen.tsx`
- Test: `frontend/src/screens/IdeaScreen.test.tsx`, `frontend/src/screens/PlanScreen.test.tsx`

**Interfaces:**
- Idea: one textarea labeled "What do you want to make?" and a submit button, disabled while empty or whitespace-only. On PLANNED it navigates to `/runs/:id/plan`. On COMING_SOON it shows a friendly coming-soon message and the suggestion with a "Make this Short instead" button, which calls `createRun(suggestion)`. A demo-mode badge shows when `demo_mode`.
- Plan: shots table (index, description, prompt, model, seconds, draft decision with its reason verbatim); forecast breakdown (drafts, expected re-rolls labeled with the rate and source, finals, total); final resolution select (480p / 720p / 1080p) → `updatePlan`; budget number input → `updatePlan` on blur, showing the server's 422 detail inline; "Monthly credits" input stored in `localStorage["ie.monthlyCredits"]`; TallyPanel. Approve button: if `forecast.total > budget`, the button stays disabled until an "Approve anyway, the cap still applies" checkbox is ticked (this is my call, see the handoff notes). On approve it navigates to `/runs/:id/drafts`.

- [ ] **Step 1: Write the failing tests.** `submit disabled for whitespace`, `coming soon shows suggestion and retries with it`, `forecast over budget requires explicit checkbox`, `budget 422 detail is shown inline`, `changing resolution calls updatePlan`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement both screens.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add Idea and Plan + cost screens"`

### Task 16: Drafts, Final, and Export (Download) screens

**Files:**
- Create: `frontend/src/screens/DraftsScreen.tsx`, `frontend/src/screens/FinalScreen.tsx`, `frontend/src/screens/ExportScreen.tsx`
- Test: `frontend/src/screens/DraftsScreen.test.tsx`, `frontend/src/screens/FinalScreen.test.tsx`

**Interfaces:**
- Drafts: one card per shot with its status (pending / rendering / ready / approved / rejected / failed), labeled "Draft" or "Full quality, draft skipped" by policy, a `<video controls muted playsinline>` for `draft_url`, attempts count, and Approve / Regenerate buttons (disabled while the run is DRAFTING). In PAUSED_BUDGET it shows a pause notice with `pause.needed` and remaining credits, a new-budget input, and "Raise budget and continue" (`raiseBudget(id, n, true)`). "Render full quality" is enabled only when every shot is approved → `finalizeRun` → `/runs/:id/final`.
- Final: progress while FINALIZING; then a `<video controls>` of `video_url`, the TallyPanel with savings labeled "actual", and a "Continue to export" link.
- Export: Phase 1 offers only **Download MP4** (`<a href={videoUrl(id)} download>`). The other export options arrive in Phase 5. Don't render disabled placeholders for them.

- [ ] **Step 1: Write the failing tests.** `render full quality disabled until all approved`, `paused run shows needed credits and raise form`, `raise budget calls API with confirm true`, `final shows actual saved`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the three screens.**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "Add Drafts, Final and Export screens"`

### Task 17: Phase 1 verification checkpoint

- [ ] **Step 1: Full test suite.** `npm test`. Expected: all backend and frontend tests pass; `uv run mypy --strict app` is clean.
- [ ] **Step 2: Real browser run with the Playwright MCP** against `npm run dev`: idea "15-second ad for a cold-brew can" → Plan shows total 1,872, baseline 1,944, "Drafts caught" estimate 72 with its formula, each shot's draft decision and reason, and the "assumption" label → approve → 3 review renders appear (1 draft, 2 full quality) → regenerate shot 2 (the drafted one) → approve all → render full quality → Final plays and shows "Drafts caught" actual 336 with its formula → Download returns an MP4. Then a second run with budget 300: confirm the pause notice, raise to 2,500, and the run completes. Then a coming-soon idea ("a 20-minute documentary"). Take screenshots at a 1440×900 desktop size and a 390×844 narrow size.
- [ ] **Step 3: `/impeccable critique`** on all five screens. Fix the material findings and re-verify with Playwright.
- [ ] **Step 4: Fresh-clone check.** Clone into a temp dir, `cp .env.example .env`, `npm install && npm run setup && npm run dev`; the app works with no keys.
- [ ] **Step 5: Commit fixes and tag.** `git commit -m "Phase 1 verification fixes"`; `git tag phase-1-demo-slice`.

---

## Handoff notes (calls made in this plan)

- **Draft policy (approved by Abaas, spec V0.4):** added to Tasks 4, 5, 6, 10, 11, 15, 16, 17. The fake plan changed from 4 × `ltx-2.5` to a 3-shot mix so the demo shows both decisions.
- **Final failure retry (spec F9):** Task 10 retries a failed final once for that shot only.

- **Approve when the forecast is over budget:** allowed only after an explicit checkbox; the hard cap still pauses the run (Task 15).
- **Overcharge above the quote** freezes the run's ledger and shows the overrun (Tasks 3 and 8). The cap is enforced on quotes, so a provider overcharge is the only way spent can exceed the budget, and it stops all further spend immediately.
- **"% of monthly plan"** uses a user-entered monthly credits figure in Phase 1 (the allowance table is TBD; `/v1/account` arrives in Phase 3).
- **Outside demo mode**, Phase 1 refuses to start with a clear message, so nobody thinks real providers exist yet.
- **Metrics:** Phase 1 persists everything F12 needs (attempts per shot, quotes, charges, budget changes). CSV/JSON export and LLM-cost logging land in Phase 2.
