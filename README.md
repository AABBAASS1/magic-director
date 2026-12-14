# Imagine Engine

> Repo name `magic-director` is kept for now. Full v1 spec: [`docs/specs/imagine-engine-v1.md`](docs/specs/imagine-engine-v1.md).

A Supercomputer-style AI agent for [Magic Hour](https://magichour.ai). Magic Hour has
no in-app agent — only an MCP and saved workflows. This one **plans before it spends**.

## How it works

1. **Shot planning.** A cheap LLM turns a script into shots and writes tight prompts.
2. **Prompt check.** A review pass fixes prompts that usually cause re-rolls.
3. **Credit forecast.** It predicts total credits, including likely retries, and waits
   for an explicit OK before spending anything.
4. **Draft-first rendering.** It renders cheap drafts, auto-checks them for drift
   (CLIP embeddings) and frozen subjects, and renders full quality only on the shots
   that get approved.
5. **Savings log.** Every run records the credits saved.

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

## v1 scope

- Short-form video only (Shorts/UGC recipe).
- Single user, local run, no auth, no deployment.
- One real provider (Magic Hour) behind the provider interface, plus a fake provider
  for tests.
- Script → shots → prompt check → credit forecast → human approval gate.
- Draft renders with automatic drift and frozen-subject checks; full-quality renders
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
- Check the backend alone with `curl http://localhost:8000/api/health`.
- `npm run setup` reinstalls the backend and frontend dependencies by hand.

Demo mode (`DEMO_MODE=true`, the default) uses a fake provider and needs no API keys.
Nothing is charged. Phase 1 is demo mode only: the real providers (and the
`MAGIC_HOUR_API_KEY` / `OPENROUTER_API_KEY` they read) arrive in Phase 2/3, and with
`DEMO_MODE=false` the backend refuses to start.

### Demo numbers

Every new demo run plans the same 3 shots and forecasts **1,877** credits (the 5-credit anchor image
plus 1,872 for the shots) against a plain full-quality baseline of **1,949**, so drafts
are estimated to save **72**. Uploading your own anchor photo takes the 5 away: 1,872 and
1,944. These use the assumed re-roll rate of 0.50. They hold until 10 runs have finished
(`REROLL_MIN_RUNS`); after that, new forecasts use the re-roll rate observed in those
runs (rounded to 2 decimals, as shown on screen), so the numbers change.

### Upgrading

Phase 1 has no database migrations. After pulling a new version, stop the app and
delete the `data/` folder (the database and rendered clips; or wherever `DATABASE_URL`
and `MEDIA_DIR` point), then start again.

## Test

```bash
npm test
```

Runs the backend tests, then the frontend tests. Tests never call a paid API.
Backend checks: `cd backend && uv run mypy --strict app && uv run ruff check app tests`.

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

## Privacy note

Once Phase 2 lands, the scripts you enter will be sent to OpenRouter to be planned.
Don't paste anything you wouldn't send to a third-party LLM provider.
