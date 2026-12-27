# Phase 3, first slice: real Magic Hour video

Goal: one real Short, made end to end by Imagine Engine, for under 800 Magic Hour credits.

## Decisions

- **Same interface.** `MagicHourProvider` implements `VideoProvider` (quote, submit, poll,
  fetch). The `SpendGate` is unchanged and stays the only code that can start a paid job.
- **Off by default.** `DEMO_MODE=true` still means the fake provider. `DEMO_MODE=false` needs
  `MAGIC_HOUR_API_KEY` and `HOST=127.0.0.1`: the app has no login, so with a real key it must
  not be reachable from other computers.
- **Quotes come from Magic Hour's free estimate endpoint**, not our catalog, so the cap is
  checked against the price that will be charged.
- **Known "no" vs unknown.** A 4xx, or a failure before the create call, is `ProviderRejected`:
  credits are released. A timeout or 5xx on the create call is retried with the same
  `Idempotency-Key` (Magic Hour returns the original project, no second charge). If it is still
  unknown, credits stay held.
- **A dropped poll is "still running"**, so a network blip never abandons a paid clip.
- **Models are limited** by `VIDEO_MODELS` (default `ltx-2.5`, 24 credits/s at 480p, works on
  every plan), so the planner can't pick one the account can't use.
- **No made-up verdicts.** With real video but no OpenRouter key, drafts say "Not checked"
  instead of showing the demo checker's scripted flag.

## The test run

3 shots x 4 s x 24 credits + 5 for the first frame = **293 credits**. The forecast on the Plan
screen says **437**, because it sets aside half again for re-rolls. The cap is 500.
At 480p every shot renders once at final quality; draft and final are the same price there.

## Tests

`httpx.MockTransport` only; no test calls Magic Hour. `python -m app.precheck` makes the free
calls (account, estimates) with the real key and prints the cost before anything is bought.

## Not in this slice

Audio (clips are joined silent), re-attaching to a running job after a restart (its credits
stay held and the clip stays in the Magic Hour library), Magic Hour's lip sync, face swap and
UGC pipelines, showing the account balance in the UI.
