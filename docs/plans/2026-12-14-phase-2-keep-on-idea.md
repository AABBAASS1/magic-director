# Phase 2: Real Planner and the Keep-on-Idea Loop — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A real OpenRouter planner turns an idea into an editable brief and a shot plan. One anchor image keeps the subject consistent across shots. A vision model checks every draft against the brief and says what is missing. Per-shot feedback rewrites only that shot. All of it runs in a dark "dusk mist" UI that could sit inside Magic Hour. Video stays on the fake provider; the real Magic Hour provider is Phase 3.

**Architecture:** One `LlmClient` seam (OpenRouter over `httpx`, plus a scripted fake). Every LLM answer passes through `validated_call()`: validate, retry once, fall back to a stronger model, then fail with zero credits spent. Each call is logged in `LlmCall`. The brief, the anchor image job and the on-brief check plug into the existing `RunService` / `SpendGate` / `DraftCheck` seams. The LLM still only plans: every credit goes through `SpendGate`.

**Tech Stack:** As Phase 1 (Python 3.12, uv, FastAPI, SQLModel, pytest, hypothesis, imageio-ffmpeg; React 19, Vite, TypeScript, Vitest). `httpx` moves from dev to runtime dependencies. There is no OpenAI SDK; OpenRouter's chat completions endpoint is called directly.

**Spec:** `docs/specs/imagine-engine-v1.md` V0.6 (F2, F2a, F7, F12, F13, F14, F15, F16). Roadmap: `docs/plans/2026-12-12-imagine-engine-v1-roadmap.md` (its Phase 2 and Phase 4 outlines are replaced by this plan).

## Global Constraints

### Money and spending
- **The LLM only plans.** No code path may call `VideoProvider.submit` except `SpendGate.submit`. That includes the anchor image and every re-roll.
- `spent + reserved + quote ≤ budget` holds before every submit. The Phase 1 stateful money proof must stay green, with the anchor job included.
- **LLM costs stay separate from credits.** LLM and vision costs are US dollars in `LlmCall.cost_usd` and are never added to Magic Hour credits.

### Behavior
- **Nothing re-renders without a user click.** `max_auto_retries_per_shot = 0`. A flag only proposes a fix.
- **Brief limits.** `must_show` holds 1 to 5 items and `avoid` holds 0 to 5. Item ids are `m1..m5` and `a1..a5`. Every `must_show` id is covered by at least one shot.
- **Anchor image.** Model `z-image-turbo`, 640px, 9:16, **5 credits** (Magic Hour docs, 2026-12-14). Shots then render image-to-video from it. A user upload replaces the anchor, costs 0 credits, and must be PNG or JPEG of at most 10 MB.
- **The vision check never blocks.** If validation still fails after retry and fallback, the result is `not_checked` and the shot can be approved.
- **Feedback changes one shot.** A rewrite changes exactly one shot's prompt; a test asserts the others are byte-identical.

### Config and environment
- **New `.env` keys:**
  - `OPENROUTER_API_KEY` (blank = demo mode, fake LLM)
  - `PLANNER_MODEL`, `SMALL_JOB_MODEL`, `FALLBACK_MODEL`, `VISION_MODEL`
  - `VISION_FALLBACK_MODEL`
  - `ANCHOR_MAX_UPLOAD_MB=10`
- **Tests.** Tests never call OpenRouter or Magic Hour. Use `httpx.MockTransport` and scripted fakes.

### UI
- **Look.** Dark dusk mist, violet primary actions, a "concept for Magic Hour" label, and no Magic Hour logo.
- **Process.** UI follows `impeccable`. `/impeccable critique` and a real-browser Playwright check happen before any screen is called done. Never copy Higgsfield's name, visuals or copy.

### Unchanged from Phase 1
- Typed, layered, TDD.
- `mypy --strict` and `ruff` stay clean.
- Servers bind `0.0.0.0`.
- No absolute paths.

## Review Focus

1. **The LLM returns prose, truncated JSON or extra fields for the brief or plan** → retry, then fallback, then the run fails with a readable error, 0 credits and one `LlmCall` row per attempt.
   Test: Task 2 `test_three_invalid_answers_fail_with_zero_credits`.
2. **The vision model answers garbage, or OpenRouter is down during drafts** → the shot shows "Not checked", can still be approved, and drafts continue.
   Test: Task 8 `test_unusable_vision_answer_is_not_checked_not_blocking`.
3. **Feedback sent while that shot is rendering, or after finals started** → 409, nothing changes. Confirming a proposal whose price changed → 409 and a fresh proposal.
   Test: Task 9 `test_feedback_rejected_while_rendering`, `test_confirm_with_stale_quote_conflicts`.
4. **The brief is edited after approval, or edited to remove every `must_show` item** → 409 / 422, plan unchanged.
   Test: Task 5 `test_brief_edit_after_approval_conflicts`, `test_brief_needs_one_must_show`.
5. **The upload is a GIF, an SVG, a renamed .exe, 0 bytes, or 11 MB** → 422 with a message, no file kept, no credits.
   Test: Task 6 `test_anchor_upload_validation`, which checks magic bytes and not just the extension.

---

## File structure

```
backend/app/llm/client.py          LlmClient protocol, LlmReply, LlmMessage
backend/app/llm/openrouter.py      OpenRouterClient (httpx)
backend/app/llm/scripted.py        ScriptedClient (tests and demo)
backend/app/llm/validated.py       validated_call(), LlmFailed, LlmCall table
backend/app/planning/schema.py     + Brief, MustShow, AvoidItem, Shot.covers, BriefResult, RewriteResult
backend/app/planning/planner.py    Planner protocol gains brief(), rewrite_shot()
backend/app/planning/prompts.py    system prompts + JSON schemas sent to the model
backend/app/planning/openrouter.py OpenRouterPlanner
backend/app/planning/fake.py       FakePlanner gains brief(), rewrite_shot()
backend/app/checks/frames.py       sample_frames()
backend/app/checks/brief_check.py  BriefChecker protocol, BriefVerdict, FakeBriefChecker, OpenRouterBriefChecker, OnBriefCheck (DraftCheck)
backend/app/anchor/upload.py       validate_upload()
backend/app/runs/models.py         + Run.brief_json, ShotRow.check_json, ShotRow.covers_json, PromptChange table, JobKind.ANCHOR, Run.anchor_path
backend/app/runs/service.py        + edit_brief, render_anchor, use_uploaded_anchor, propose_feedback, confirm_feedback, cancel_feedback
backend/app/api/runs.py            + PUT brief, POST anchor (upload), POST anchor/regenerate, feedback endpoints
frontend/src/styles/tokens.css     dusk palette
frontend/src/layout/Ambient.css    dusk mist
frontend/src/components/BriefChecklist.tsx, OnBriefChips.tsx, FeedbackBox.tsx, AnchorCard.tsx, TallySummary.tsx
```

---

### Task 1: LLM client seam and call log

**Files:**
- Create: `backend/app/llm/{__init__,client,openrouter,scripted}.py`
- Modify: `backend/pyproject.toml` (move `httpx` to runtime dependencies), `backend/app/config.py`, `.env.example`
- Test: `backend/tests/llm/test_openrouter_client.py`

**Interfaces:**
- Produces:
  - `LlmMessage = dict[str, Any]` (OpenAI chat format; images as `{"type":"image_url","image_url":{"url":"data:image/jpeg;base64,..."}}`)
  - `@dataclass(frozen=True) LlmReply(content: str, model: str, tokens_in: int, tokens_out: int, cost_usd: float)`
  - `class LlmClient(Protocol): def complete(self, model: str, messages: list[LlmMessage], json_schema: dict[str, Any] | None) -> LlmReply`
  - `class LlmUnavailable(Exception)`: network error, timeout, or a 5xx/429 after one retry
  - `OpenRouterClient(api_key: str, http: httpx.Client)`: POSTs to `https://openrouter.ai/api/v1/chat/completions` with `response_format={"type":"json_schema",...}` when a schema is given, and `usage={"include": True}` so cost comes back.
  - `ScriptedClient(replies: list[str | Exception])`: returns or raises them in order and records every request in `.calls`.
  - `Settings` fields: `openrouter_api_key: str = ""`, `planner_model`, `small_job_model`, `fallback_model`, `vision_model`, `vision_fallback_model` (defaults filled with current cheap OpenRouter ids, marked "check before Phase 3" in `.env.example`), `anchor_max_upload_mb: int = 10`, and a property `llm_enabled: bool = bool(openrouter_api_key)`.

- [ ] **Step 1: Write the failing tests.**
  - `test_sends_schema_and_reads_usage`: a MockTransport returns `{"choices":[{"message":{"content":"{}"}}],"usage":{"prompt_tokens":10,"completion_tokens":5,"cost":0.0001},"model":"x"}`. Assert the reply fields, that the request JSON had `response_format.type == "json_schema"`, and that the `Authorization: Bearer k` header was sent.
  - `test_server_error_retries_once_then_unavailable`: two 503s raise `LlmUnavailable`, with exactly 2 requests.
  - `test_api_key_never_in_exception_text`: on any failure, `"k-secret" not in str(exc)`.
- [ ] **Step 2:** Run `uv --directory backend run pytest tests/llm -v` and expect FAIL (module missing).
- [ ] **Step 3:** Implement the code above. Use a timeout of 60 s.
- [ ] **Step 4:** Run the tests and expect PASS. Then run `mypy app` and `ruff check` and expect them clean.
- [ ] **Step 5:** Commit with the message `LLM client seam: OpenRouter over httpx, scripted fake`.

### Task 2: validated_call with retry, fallback and the LlmCall log

**Files:**
- Create: `backend/app/llm/validated.py`
- Modify: `backend/app/runs/models.py` (import the `LlmCall` table so `init_db` creates it)
- Test: `backend/tests/llm/test_validated_call.py`

**Interfaces:**
- Consumes: the Task 1 `LlmClient` and `LlmReply`.
- Produces:
  - `class LlmCall(SQLModel, table=True)`: `id`, `created_at`, `run_id: str | None`, `purpose: str` (one of `route|brief|plan|rewrite|fix|vision`), `model`, `tokens_in`, `tokens_out`, `cost_usd`, `valid: bool`, `is_fallback: bool`, `error: str | None`.
  - `class LlmFailed(Exception)`: carries `purpose` and the last validation error.
  - `def validated_call(client: LlmClient, session: Session, *, run_id: str | None, purpose: str, primary: str, fallback: str, messages: list[LlmMessage], schema: type[T]) -> T`. `T` is bound to `BaseModel`. The call order is primary, then primary again with the validation error appended as a user message, then fallback. It writes one `LlmCall` row per attempt.

- [ ] **Step 1: Write the failing tests** (they use `ScriptedClient` and an in-memory session):
  - `test_valid_first_answer`: one call, one row with `valid=True`.
  - `test_invalid_then_valid_retries_same_model`: the second request's model equals primary, and its last message contains the validation error text.
  - `test_two_invalid_then_fallback_valid`: the third request uses the fallback model, and the row has `is_fallback=True`.
  - `test_three_invalid_answers_fail_with_zero_credits`: raises `LlmFailed`, writes 3 rows with `valid=False`, and leaves no `Job` rows.
  - `test_unavailable_counts_as_an_attempt`: `LlmUnavailable` from the scripted client moves on to the next attempt.
- [ ] **Step 2:** Run the tests and expect FAIL.
- [ ] **Step 3:** Implement the code above.
- [ ] **Step 4:** Run the tests and expect PASS.
- [ ] **Step 5:** Commit with the message `validated_call: retry, fallback, log every LLM attempt`.

### Task 3: Brief schema and covers

**Files:**
- Modify: `backend/app/planning/schema.py`, `backend/app/planning/planner.py`, `backend/app/planning/fake.py`
- Test: `backend/tests/planning/test_brief_schema.py`, `backend/tests/planning/test_fake_planner.py`

**Interfaces:**
- Produces:
  - `MustShow(id: Literal["m1".."m5"], text: str 1..80)`
  - `AvoidItem(id: Literal["a1".."a5"], text: str 1..80)`
  - `Brief(subject: str 1..120, product: str | None ≤120, setting: str 1..120, style: str 1..120, hook: str 1..160, must_show: list[MustShow] 1..5, avoid: list[AvoidItem] 0..5)`, which rejects duplicate ids.
  - `Shot.covers: list[str]` (default `[]` for Phase 1 rows)
  - `Plan.validate_against(brief: Brief) -> None`, which raises `ValueError("must_show m2 is not covered by any shot")` or `"shot 1 covers unknown item m9"`.
  - `BriefResult(brief: Brief, model_used, tokens_in, tokens_out, cost_usd)`
  - `RewriteResult(prompt: str 1..1000, reason: str ≤200)`
  - `Planner` gains `brief(idea: str) -> BriefResult`, and `plan(idea: str, brief: Brief, preset: str | None) -> PlanResult` (now takes the brief), and `rewrite_shot(brief: Brief, shot: Shot, feedback: str) -> RewriteResult`.
  - `FakePlanner`: a deterministic brief made from the idea's topic, with `must_show` `m1` "the product, clearly visible" and `m2` "the product in use". Shot 0 covers `m1`, shot 1 covers `m2`, shot 2 covers `m1`. Every prompt contains `brief.subject`, `brief.setting` and `brief.style`. `rewrite_shot` returns `f"{shot.prompt}. {feedback}"`, trimmed to 1000.

- [ ] **Step 1: Write the failing tests:**
  - `test_brief_needs_one_must_show`: an empty `must_show` raises `ValidationError`.
  - `test_brief_rejects_duplicate_ids`
  - `test_uncovered_must_show_fails_validation`
  - `test_unknown_cover_id_fails_validation`
  - `test_fake_prompts_carry_brief_words`
  - The Phase 1 pinned numbers (forecast 1,872 and the rest) still hold with the new fake plan.
- [ ] **Step 2:** Run the tests and expect FAIL. **Step 3:** Implement. **Step 4:** Run the whole backend suite and expect PASS (Phase 1 callers of `plan()` get updated in this task). **Step 5:** Commit.

### Task 4: OpenRouterPlanner

**Files:**
- Create: `backend/app/planning/prompts.py`, `backend/app/planning/openrouter.py`
- Test: `backend/tests/planning/test_openrouter_planner.py`

**Interfaces:**
- Consumes: Task 2 `validated_call`, Task 3 schemas.
- Produces: `OpenRouterPlanner(client: LlmClient, session_factory: Callable[[], Session], settings: Settings)`, which implements `Planner`.
  - `route` uses `small_job_model`.
  - `brief`, `plan` and `rewrite_shot` use `planner_model`, with `fallback_model` as the fallback.
  - The JSON schema sent to the model is `Model.model_json_schema()`.
  - The `plan` prompt lists the catalog's image-to-video models with their per-second rates, the brief, and the rule "every must_show id covered".
  - After `validated_call`, `plan()` also runs `Plan.validate_against(brief)`. A `ValueError` there counts as an invalid answer, so the validation hook is part of `validated_call` (add an optional `extra_check: Callable[[T], None]` parameter to Task 2's signature).

- [ ] **Step 1: Write the failing tests**, scripted through `ScriptedClient`:
  - `test_plan_uses_brief_and_catalog_models`: the request text contains the brief subject and `ltx-2.5`.
  - `test_plan_missing_cover_is_retried`
  - `test_route_uses_small_job_model`
  - `test_rewrite_returns_only_a_prompt`
- [ ] **Steps 2–5:** Run the tests and expect FAIL. Implement. Run the tests and expect PASS. Commit.

### Task 5: Brief on the run, editable before approval

**Files:**
- Modify: `backend/app/runs/models.py` (`Run.brief_json: str | None`, `ShotRow.covers_json: str = "[]"`), `backend/app/runs/service.py`, `backend/app/api/runs.py`, `backend/app/api/schemas.py`, `backend/app/main.py` (pick `OpenRouterPlanner` when `settings.llm_enabled`, otherwise `FakePlanner`)
- Test: `backend/tests/api/test_brief.py`

**Interfaces:**
- Produces:
  - `RunService.create_run` calls `brief()` then `plan(idea, brief, preset)`. `LlmFailed` sets the run to FAILED with reason "The planner could not make a valid plan" and spends 0 credits.
  - `RunService.edit_brief(run_id: str, brief: Brief) -> Run`: allowed only in `PLANNED`, using a compare-and-set `WHERE status='PLANNED'`. It re-plans and re-forecasts, and resets `approved_at`.
  - `PUT /api/runs/{id}/brief` with body `Brief` returns 200 with `RunOut`, 409 when not PLANNED, and 422 when the schema is invalid.
  - `RunOut.brief: Brief | None`, `ShotOut.covers: list[str]`.

- [ ] **Step 1: Write the failing tests:**
  - `test_create_run_stores_brief`
  - `test_edit_brief_replans_and_reprices`
  - `test_brief_edit_after_approval_conflicts`
  - `test_brief_needs_one_must_show` (the API returns 422)
  - `test_planner_failure_fails_run_with_zero_credits`
- [ ] **Steps 2–5:** Run the tests and expect FAIL. Implement. Run the tests and expect PASS. Commit.

### Task 6: Anchor frame (generate or upload) through the gate

**Files:**
- Modify:
  - `backend/app/job_kind.py` (add `ANCHOR`)
  - `backend/app/catalog/catalog.json` + `catalog.py`: an `images` section `{"z-image-turbo": {"640px": 5}}` with `source` and `retrieved: 2026-12-14`; video models gain `"image_to_video": true`
  - `backend/app/providers/base.py`: `JobSpec` gains `image_path: str | None = None` and `aspect: str = "9:16"`
  - `backend/app/providers/fake.py`: ANCHOR writes a 360×640 PNG; video jobs record `image_path`
  - `backend/app/forecast/forecast.py`: `Forecast.anchor: int` (5), included in `total` and with its own formula line
  - `backend/app/runs/service.py`, `backend/app/api/runs.py`
- Create: `backend/app/anchor/upload.py`
- Test: `backend/tests/anchor/test_anchor.py`, `backend/tests/spend/test_gate_stateful.py` (add an anchor rule)

**Interfaces:**
- Produces:
  - `validate_upload(data: bytes, max_mb: int) -> Literal["png","jpeg"]`. It raises `InvalidUpload(message)` and checks magic bytes `\x89PNG` / `\xff\xd8\xff`.
  - `RunService.render_anchor(run_id)` runs first inside `render_drafts`. It skips when `Run.anchor_path` is set.
  - `RunService.use_uploaded_anchor(run_id, data: bytes) -> Run` is allowed in PLANNED only, and removes `anchor` from the forecast.
  - `POST /api/runs/{id}/anchor` (multipart `file`) accepts an upload. `POST /api/runs/{id}/anchor/regenerate` is allowed once and only before drafts start; it is priced through the gate.
  - All draft and final `JobSpec`s carry `image_path=run.anchor_path`.
- Pinned numbers: forecast total becomes **1,877** (1,872 + 5); baseline becomes 1,949; drafts caught stays 72. Update the Phase 1 pins and the README "Demo numbers" note.

- [ ] **Step 1: Write the failing tests:**
  - `test_anchor_rendered_once_before_drafts_through_gate`
  - `test_every_shot_uses_anchor_image`
  - `test_uploaded_anchor_costs_nothing` (forecast drops by 5)
  - `test_anchor_upload_validation` (gif, svg, exe renamed .png, 0 bytes, 11 MB → `InvalidUpload`)
  - The stateful invariant `never_over_the_cap_by_the_rows` holds with an `anchor` rule.
- [ ] **Steps 2–5:** Run the tests and expect FAIL. Implement. Run the full backend suite and expect PASS. Commit.

### Task 7: Frame sampling

**Files:**
- Create: `backend/app/checks/{__init__,frames}.py`
- Test: `backend/tests/checks/test_frames.py`

**Interfaces:**
- Produces: `sample_frames(video: Path, count: int = 3, max_side: int = 512) -> list[bytes]`. It returns JPEG bytes at 5%, 50% and 95% of the duration via imageio-ffmpeg, and raises `FrameError` on an unreadable file.

- [ ] **Step 1: Write the failing tests:**
  - `test_three_jpegs_from_fake_clip`, which uses the fake provider's generated clip and checks each item starts with `\xff\xd8`.
  - `test_unreadable_file_raises`
- [ ] **Steps 2–5:** Run the tests and expect FAIL. Implement. Run the tests and expect PASS. Commit.

### Task 8: On-brief check

**Files:**
- Create: `backend/app/checks/brief_check.py`
- Modify: `backend/app/runs/models.py` (`ShotRow.check_json: str | None`), `backend/app/runs/service.py` (`OnBriefCheck` is the default `DraftCheck` and stores its verdict), `backend/app/api/schemas.py` (`ShotOut.check: BriefVerdictOut | None`)
- Test: `backend/tests/checks/test_brief_check.py`

**Interfaces:**
- Produces:
  - `ItemVerdict(id: str, state: Literal["seen","missing","unclear"], note: str ≤120)`
  - `BriefVerdict(items: list[ItemVerdict], avoid_seen: list[ItemVerdict])`
  - `class BriefChecker(Protocol): def check(self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int) -> BriefVerdict` (`attempt` is the shot's draft attempt number, 1-based; the real checker ignores it)
  - `FakeBriefChecker`: deterministic. On shot index 1's first draft it marks `m2` (which shot 1 covers) missing with the note "Product not shown in use"; everything else is seen. So the demo shows one flag, and the re-roll after feedback passes.
  - `OpenRouterBriefChecker(client, session_factory, settings, run_id)`: `validated_call` with `purpose="vision"`, `vision_model`, `vision_fallback_model`, and the frames as data-URL images.
  - `OnBriefCheck.check(shot, video) -> CheckResult`:
    - `flagged = any missing among covers or any avoid_seen`
    - `label` = "On brief" / "Logo missing" (the first missing item's text + " missing") / "Not checked"
    - `score` = seen ÷ covered
  - On `LlmFailed` or `FrameError`, the result is `CheckResult(flagged=False, label="Not checked", score=None)`.
  - A fix suggestion is made only when the check is flagged: `RunService` calls `planner.rewrite_shot(brief, shot, feedback=verdict text)` and stores it as a pending proposal (Task 9 model) with its quote. It is never submitted.

- [ ] **Step 1: Write the failing tests:**
  - `test_missing_cover_flags_with_reason`
  - `test_avoid_item_seen_flags`
  - `test_unusable_vision_answer_is_not_checked_not_blocking`: three invalid answers give "Not checked", and `approve_shot` still works.
  - `test_flag_proposes_fix_without_spending` (Job count unchanged)
  - `test_vision_cost_logged_not_in_credits`
- [ ] **Steps 2–5:** Run the tests and expect FAIL. Implement. Run the full backend suite and expect PASS. Commit.

### Task 9: Per-shot feedback (propose, confirm, cancel)

**Files:**
- Modify: `backend/app/runs/models.py` (`PromptChange` table: `id, run_id, shot_id, created_at, feedback, old_prompt, new_prompt, reason, quote, status: proposed|applied|cancelled, source: user|check`), `backend/app/runs/service.py`, `backend/app/api/runs.py`, `backend/app/api/schemas.py`
- Test: `backend/tests/api/test_feedback.py`

**Interfaces:**
- Produces:
  - `RunService.propose_feedback(run_id, shot_id, feedback: str 1..500) -> PromptChange`. It is allowed when the run is `DRAFTS_READY` and the shot is not rendering or approved. It replaces any earlier proposal for that shot, and its `quote` is the re-roll cost.
  - `RunService.confirm_feedback(run_id, shot_id, change_id, quote: int) -> Transition`. It returns 409 if the change is not the latest proposal or the quote differs. Otherwise it sets `ShotRow.prompt = new_prompt` with a compare-and-set, marks the change `applied`, and re-rolls through the existing `reject_shot` render path (gate, cap, pause).
  - `RunService.cancel_feedback(run_id, shot_id, change_id) -> None`
  - Routes:
    - `POST /api/runs/{id}/shots/{shot_id}/feedback` → 201 `PromptChangeOut`
    - `POST .../feedback/{change_id}/confirm` with body `{quote}` → 202
    - `POST .../feedback/{change_id}/cancel` → 204
  - `ShotOut.proposal: PromptChangeOut | None` and `ShotOut.history: list[PromptChangeOut]`

- [ ] **Step 1: Write the failing tests:**
  - `test_feedback_rewrites_only_that_shot` (the other prompts are byte-identical)
  - `test_confirm_rerolls_through_gate_and_cap` (with budget 300 it pauses, as in Phase 1)
  - `test_cancel_keeps_old_prompt`
  - `test_feedback_rejected_while_rendering`
  - `test_confirm_with_stale_quote_conflicts`
  - `test_feedback_after_finals_conflicts`
- [ ] **Steps 2–5:** Run the tests and expect FAIL. Implement. Run the full backend suite and expect PASS. Commit.

### Task 10: Frontend data layer

**Files:**
- Modify: `frontend/src/api/types.ts`, `frontend/src/api/client.ts`
- Test: `frontend/src/api/client.test.ts`

**Interfaces:**
- Produces:
  - Types: `Brief`, `MustShow`, `AvoidItem`, `BriefVerdict`, `PromptChange`; `ShotOut.covers/check/proposal/history`; `RunOut.brief/anchor_url`.
  - Client:
    - `editBrief(runId, brief)`
    - `uploadAnchor(runId, file)`
    - `regenerateAnchor(runId)`
    - `proposeFeedback(runId, shotId, text)`
    - `confirmFeedback(runId, shotId, changeId, quote)`
    - `cancelFeedback(runId, shotId, changeId)`
  - A 409 surfaces as `ApiError` with `status === 409`.

- [ ] **Steps 1–5:** For each function, write a failing test for the method, URL and body. Run it and expect FAIL. Implement. Run it and expect PASS. Commit.

### Task 11: Dusk mist look (impeccable)

**Files:**
- Modify: `frontend/src/styles/tokens.css`, `frontend/src/styles/global.css`, `frontend/src/layout/Ambient.css`, `frontend/src/layout/Shell.tsx` + `Shell.css`, `DESIGN.md`, `.impeccable/surfaces/frontend-src-app-tsx.md`
- Test: `frontend/src/layout/Layouts.test.tsx`

**Interfaces:**
- Produces: the dark tokens below. Credit hues are re-checked for ≥ 4.5:1 text contrast and ≥ 3:1 for fills on the dark ground.
  - `--color-canvas: #0d0b1a`
  - `--color-ink: #f4f2ff`
  - `--fill-primary` violet gradient
  - glass `rgba(255,255,255,0.06–0.1)`
  The top bar shows `<span class="pill">Concept for Magic Hour</span>`.

- [ ] **Step 1:** Run `/impeccable` with the brief "dusk mist inside Magic Hour" (mode Operate) and read `craft-floor.md`.
- [ ] **Step 2:** Write a failing test, `test_concept_label_in_top_bar`.
- [ ] **Step 3:** Implement the tokens, the ambient dusk lights (indigo, violet and a warm horizon glow; keep the work light) and the label.
- [ ] **Step 4:** Run the tests and expect PASS. Run `impeccable detect` on `frontend/src` and expect no new contrast findings.
- [ ] **Step 5:** Commit.

### Task 12: Plan screen: brief checklist and a calmer layout

**Files:**
- Create: `frontend/src/components/BriefChecklist.tsx` (+ test), `frontend/src/components/TallySummary.tsx` (+ test)
- Modify: `frontend/src/screens/PlanScreen.tsx`, `frontend/src/layout/Layouts.tsx` (rail becomes `TallySummary`, which opens the full `TallyPanel`)

**Interfaces:**
- Consumes: Task 10 `editBrief`.
- Produces:
  - `BriefChecklist({brief, editable, onSave})`: the subject line plus must-show and avoid chips, with add, edit and remove. Save is disabled when `must_show` is empty.
  - `TallySummary({tally, budget})`: one line, "1,877 of 2,500 credits", plus a capsule meter and an Open button.

- [ ] **Step 1: Write the failing tests:**
  - `shows the brief as a checklist`
  - `saves an edited brief and shows the new price`
  - `cannot save a brief with no must-show item`
  - `one Show the math per screen`
  - `the tally is one line until opened`
- [ ] **Steps 2–4:** Run the tests and expect FAIL. Implement. Run the tests and expect PASS.
- [ ] **Step 5:** Run `/impeccable critique` on Plan and fix P0/P1. Then commit.

### Task 13: Drafts screen: anchor, on-brief chips, feedback

**Files:**
- Create: `frontend/src/components/AnchorCard.tsx`, `OnBriefChips.tsx`, `FeedbackBox.tsx` (+ tests)
- Modify: `frontend/src/screens/DraftsScreen.tsx`, `frontend/src/screens/FinalScreen.tsx` (calmer: one number, one action, a receipt lists prompt changes)

**Interfaces:**
- Consumes: Task 10 client functions.
- Produces:
  - `OnBriefChips({check, covers, brief})` shows "✓ Product visible" / "✗ Logo missing" / "Not checked".
  - `FeedbackBox({shot, onPropose, onConfirm, onCancel})` shows the old and new prompt and "Re-roll for N credits".
  - `AnchorCard({run})` shows the image, an "Upload your own photo" input and "Make a new one (5 credits)".

- [ ] **Step 1: Write the failing tests:**
  - `a flagged shot says what is missing`
  - `feedback shows old and new prompt and the price before spending`
  - `confirm sends the quoted price`
  - `a 409 on confirm reloads the proposal`
  - `upload rejects a GIF before sending`
- [ ] **Steps 2–4:** Run the tests and expect FAIL. Implement. Run the tests and expect PASS.
- [ ] **Step 5:** Run `/impeccable critique` on Drafts and Final and fix P0/P1. Then commit.

### Task 14: Demo, docs and the full-flow check

**Files:**
- Modify: `README.md` (new `.env` keys, what is sent to OpenRouter, demo numbers 1,877), `.env.example`, `docs/plans/2026-12-12-imagine-engine-v1-roadmap.md` (Phases 2 and 4 now point here; CLIP removed)
- Test: Playwright full flow (node Playwright, since the Playwright MCP is not available in the cloud session; disclose this)

- [ ] **Step 1:** Fresh clone, then `npm install && npm run dev` with no keys. The demo runs Idea → brief → anchor → drafts (one flagged "Logo missing") → feedback → re-roll → final → download.
- [ ] **Step 2:** With `OPENROUTER_API_KEY` set, the owner runs one real plan and one real vision check on fake clips, and the `LlmCall` costs show in the receipt. This is the owner's step, because their key never enters the cloud session.
- [ ] **Step 3:** Run the whole backend and frontend suites, `mypy`, `ruff`, `oxlint` and the build.
- [ ] **Step 4:** Update PR #1, or open the Phase 2 PR if #1 has merged. Include the A-to-Z walkthrough and the skill used per task.
