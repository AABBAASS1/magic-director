# Imagine Engine

> Repo name `magic-director` is kept for now. Full v1 spec: [`docs/specs/imagine-engine-v1.md`](docs/specs/imagine-engine-v1.md).

A Supercomputer-style AI agent for [Magic Hour](https://magichour.ai). Magic Hour has
no in-app agent — only an MCP and saved workflows. This one **plans before it spends**.

## How it works

1. **Idea to brief.** A planner LLM turns your idea into an editable brief: subject, setting,
   style, hook, 1 to 5 "must show" items and up to 5 things to avoid.
2. **Shot plan.** The same planner writes tight shot prompts. Every must-show item is covered
   by at least one shot. Code validates every answer; the LLM only plans.
3. **Credit forecast.** It predicts total credits, including likely retries, and waits
   for an explicit OK before spending anything.
4. **First frame.** One anchor image keeps the subject the same across shots. You use it,
   regenerate it once, or upload your own photo (free).
5. **Draft-first rendering.** It renders cheap drafts and a vision model checks each one
   against the brief ("the product in use missing"). A flagged shot only proposes a fix:
   nothing re-renders without your click, and code enforces the budget you approved.
6. **Savings log.** Every run records the credits saved.

## Structure

- **Agent core** — general planning / approval / render loop, recipe-agnostic.
- **Recipes** — task-specific playbooks on top of the core. Shorts/UGC is the first
  and only recipe in v1.
- **Output options** — chosen at the end of a run: download the files, or
  "Open YouTube Studio" with an AI-written title, description and tags, or upload
  directly to your own YouTube channel (private by default).
- **Providers** — every render backend sits behind one interface. Magic Hour first,
  plus a fake provider for tests.

## Stack

- FastAPI backend (`backend/`)
- React dashboard (`frontend/`)
- Runs locally
- LLM calls go to OpenRouter (planner and vision). Video is still the fake provider until Phase 3.

## v1 scope

- Short-form video only (Shorts/UGC recipe).
- Single user, local run, no auth, no deployment.
- One real provider (Magic Hour) behind the provider interface, plus a fake provider
  for tests.
- Script → shots → prompt check → credit forecast → human approval gate.
- Draft renders with an automatic on-brief check (vision model); full-quality renders
  only on approved shots.
- Per-run credits-saved log.
- Output: download, open YouTube Studio with generated title / description / tags, or
  direct upload to the owner's own channel (private by default).

## Later

- Longer videos; long-form editing / timeline.
- Teams: multiple users, shared runs, roles.
- Public multi-user YouTube upload (needs Google app verification); TikTok upload.
- More recipes beyond Shorts/UGC.
- MCP server.
- Ad / hook variations; full UGC variation batch (8–12); public model comparison tool.
- Per-shot plan edits before approval (drop a shot, change its model or length).
- Unapprove a shot before full quality (take back an approval on the Drafts step).

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12+ for you)
- Node.js 20 or newer (includes npm)
- ffmpeg is bundled through `imageio-ffmpeg`, so you don't install it yourself.

## Run it (fresh clone)

Copy and paste this whole block (macOS, Linux, or Git Bash on Windows):

```bash
git clone <this-repo-url> imagine-engine
cd imagine-engine
npm install
npm run dev
```

- `npm install` installs everything: the root dev runner, the backend (`uv sync`) and
  the frontend (`npm install` in `frontend/`). It also creates `.env` from `.env.example`
  if you don't have one yet.
- `npm run dev` checks the same things again (so it never starts on missing installs),
  then starts the backend (port `BACKEND_PORT`, default 8000) and the frontend (port
  `FRONTEND_PORT`, default 5173) together. Open `http://localhost:5173`.
- If an old run of this app still holds those ports (say a terminal was closed without
  Ctrl+C), `npm run dev` stops it first and says so. It never touches another program:
  if something else holds a port, it prints one line telling you which, and stops. If one
  server fails to start, the other stops too, so nothing is left half-running.
- Check the backend alone with `curl http://localhost:8000/api/health`.
- `npm run setup` reinstalls the backend and frontend dependencies by hand.

Demo mode (`DEMO_MODE=true`, the default) uses a fake video provider and a fake planner and
needs no API keys. Nothing is charged and nothing leaves your computer. The real Magic Hour
provider arrives in Phase 3, so with `DEMO_MODE=false` the backend still refuses to start.
Video stays fake even when you add an OpenRouter key (see "Using OpenRouter" below).

### The demo, A to Z

Open `http://localhost:5173` after `npm run dev`, with no keys set.

1. **Idea.** Type an idea and continue.
2. **Plan.** Read the brief and the 3 shots. Edit the brief (for example add a must-show
   item), save, and watch the price update. Approve the budget.
3. **First frame.** Only the anchor image renders (5 credits). Press "Use this image", or
   regenerate it once, or choose your own photo instead.
4. **Drafts.** Shot 2 comes back flagged ("the product in use missing") with a suggested fix.
   Open it, read the old and new prompt with the changes marked, and press Re-roll for the
   quoted price. The re-rolled shot passes the check. Approve all shots.
5. **Final.** Full-quality renders for the approved shots, then download the MP4.

### Demo numbers

Every new demo run plans the same 3 shots and forecasts **1,877** credits (the 5-credit anchor image
plus 1,872 for the shots) against a plain full-quality baseline of **1,949**, so drafts
are estimated to save **72**. Uploading your own anchor photo takes the 5 away: 1,872 and
1,944. These use the assumed re-roll rate of 0.50. They hold until 10 runs have finished
(`REROLL_MIN_RUNS`); after that, new forecasts use the re-roll rate observed in those
runs (rounded to 2 decimals, as shown on screen), so the numbers change.

### Upgrading

There are no database migrations yet. After pulling a new version, stop the app and
delete the `data/` folder (the database and rendered clips; or wherever `DATABASE_URL`
and `MEDIA_DIR` point), then start again.

## Test

```bash
npm test
```

Runs the backend tests, then the frontend tests. Tests never call a paid API or OpenRouter.
Backend checks: `cd backend && uv run mypy --strict app && uv run ruff check app tests`.
Frontend checks: `cd frontend && npx tsc -b && npm run lint && npm run build`.

**Full-flow check.** The browser check of the whole flow above (fresh clone, install, one-command
start with no keys, then every step in Chromium at 1440x900 @2x) was driven with Node
Playwright, because the Playwright MCP was not available in the cloud session it was built in.

## Running on another computer

Both servers listen on `0.0.0.0`, so you can run the app on a powerful machine and use
it from your laptop over the same network.

1. On the machine running the app, find its LAN IP:
   - Windows: `ipconfig` (look for "IPv4 Address")
   - macOS: `ipconfig getifaddr en0`
   - Linux: `hostname -I`
2. On your laptop, open `http://<that-ip>:5173`.
3. If the page doesn't load, allow incoming connections on ports 5173 and 8000 in
   that machine's firewall. Change the ports with `FRONTEND_PORT` / `BACKEND_PORT` in `.env`.

There is no login, so only do this on a network you trust.

## Using OpenRouter (optional)

Add `OPENROUTER_API_KEY` to `.env` and the planner and the on-brief check use real models
instead of the fake ones. Blank key means demo mode: **nothing is sent anywhere**.

| Variable | What it is | Default |
|---|---|---|
| `OPENROUTER_API_KEY` | Your OpenRouter key. Blank = fake LLM. | blank |
| `PLANNER_MODEL` | Brief and shot plan | `deepseek/deepseek-chat` |
| `SMALL_JOB_MODEL` | Cheap jobs (routing, rewrites) | `deepseek/deepseek-chat` |
| `FALLBACK_MODEL` | Used when the first model's answers fail validation twice | `anthropic/claude-sonnet-4.5` |
| `VISION_MODEL` | The on-brief check of each draft | `google/gemini-2.5-flash` |
| `VISION_FALLBACK_MODEL` | Fallback for the vision check | `openai/gpt-4o-mini` |
| `ANCHOR_MAX_UPLOAD_MB` | Largest uploaded anchor photo (PNG or JPEG) | `10` |

The model ids are placeholders: check they still exist on OpenRouter before real use.

**Exactly what is sent to OpenRouter:**

- your idea text;
- the brief (subject, setting, style, hook, must-show and avoid items);
- the shot prompts, when a shot is rewritten;
- the feedback text you type, or the "missing" note from the check when you accept a
  suggested fix;
- for the vision check, 3 JPEG frames (start, middle, end, longest side 512 px) from each
  draft clip, with the brief items they are checked against.

Nothing else is sent: no API keys, no uploaded anchor photo, no video files. Don't paste
anything into the idea or feedback boxes that you wouldn't send to a third-party LLM
provider. LLM cost is US dollars (shown in the receipt) and is kept apart from Magic Hour
credits.

If a model's answer fails validation, the call retries once, then tries the fallback, then
fails with zero credits spent. If the vision check cannot answer, the shot shows "Not checked"
and can still be approved.

## Known limits

- The `image_to_video` flags on every catalog model are **unverified** against Magic Hour's
  docs (the build environment could not reach magichour.ai). Confirm them before Phase 3.
- SQLite only. The anchor job uses a sentinel `shot_id` (`"anchor"`), and some enum columns
  have fixed lengths; both would need a migration on Postgres.
- `SpendGate` holds a database transaction around `provider.submit`. That is fine for the
  instant fake provider, but it must move outside the lock before the real Magic Hour
  provider (Phase 3), which polls for minutes.
