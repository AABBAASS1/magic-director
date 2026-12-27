# Change the finished video by typing (spec F19)

Asked for by the owner after the first finished real run ("add a bit of darkness for every
scene"). That run ended with 47 credits under its cap and its cheapest shot costs 48, so the
cap rule in F19 is not an edge case.

Data:

- `Cut`: one version of the final video. Its clips (job, prompt, opening picture, look) as JSON,
  and its own MP4. `Run.current_cut_id` says which one is shown. Runs finished before this
  get their version 1 the first time they are edited.
- `FinalEdit`: one typed request: `proposed`, `rendering`, `done`, `failed`, `cancelled`, `refused`.

The run stays `FINAL_READY` the whole time. A failed or refused remake can then never cost
the user the video they already have.

Tasks, each test first:

1. `assembly/look.py`: the look as numbers, how two add up, the ffmpeg filter, one clip.
2. `EditPlan` schema with its checks; the OpenRouter prompt; the demo planner's word rules.
3. `runs/final_edits.py`: look change, proposal, confirm (price, cap), render, versions, restart.
4. Tally: remakes on both sides. Progress: a remake is timed like a full-quality clip.
5. API: `POST /edits`, `/edits/{id}/confirm`, `/edits/{id}/cancel`, `/cuts/{id}/use`.
6. Final screen: press a shot, type, versions, proposal. Browser check, critique.
