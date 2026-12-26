# Previews and progress (spec F14, F17, F18)

Asked for by the owner after the first real run: planning took 57 seconds with no sign of
how far it was, and there was nothing to look at before paying for video.

The flow after Approve:

    3 photos of the main shot -> ANCHOR_READY (pick one)
      -> 1 picture per shot   -> PREVIEWS_READY (accept, or redo one)
      -> clips                -> DRAFTS_READY, as before

Every task ends with tests; the money rules (nothing bought before an accept, the cap) are proven by them.

1. **Faster planner.** Default to `deepseek/deepseek-v4.1-flash-1214`, ask OpenRouter for the
   fastest provider that supports the plan's format, reasoning off for DeepSeek. If no
   provider fits those options, ask once more without them.
2. **Pricing.** `catalog.images.edits`; `Forecast.takes`, `Forecast.stills`. The stored
   forecast decides the flow, so a plan approved at an old price runs the old way.
3. **Three takes.** `_ensure_anchor` buys until the run has its takes; accept takes the
   chosen job id. The takes are the run's finished ANCHOR jobs, so nothing new is stored.
4. **Shot pictures.** `JobKind.STILL`, `ShotRow.still_done`, `Run.previews_accepted`,
   `PREVIEWS_READY`. Budget pause, restart and redo each get a test.
5. **Progress.** `app/progress.py` is pure. `Job.finished_at` and `LlmCall.seconds` record
   real durations. The client sends the run's id with the idea and reads
   `GET /api/runs/{id}/planning` while it waits.
6. **Screens.** Percentage on Idea, Drafts and Final; the three photos; the shot pictures.
   Browser check and critique.
