# Imagine Engine

**A plan-before-you-spend agent for AI video, built as a concept feature for [Magic Hour](https://magichour.ai).**

You type one idea for a Short or UGC ad. It writes a brief and a shot plan, tells you
exactly what it will cost in credits, and spends nothing until you approve. Then it
renders cheap drafts first, checks each draft against your brief with a vision model,
and only pays for full quality on shots that actually match your idea.

![A real run, sped up: idea, plan, pictures, clips, final video, then deleting two shots](docs/screenshots/demo.gif)

> **Honest status: a working concept, not an official Magic Hour product.**
> The recording above is a real run, sped up: real planner, real Magic Hour clips, real credits.
> So far it has finished two real videos at 480p, for 453 and 400 credits, each under a 500 cap.
> Neither run saved credits: at 480p, which was the only size used, a draft costs the same as the
> final clip. The savings in the demo screenshots come from the scripted demo, at 1080p.
> **Out of the box the app runs in demo mode,** with a fake video provider and a scripted
> planner, so you can try it for free. Its clips are short 3D scenes (`scripts/demo-clips`), not
> AI output. To make real video, see [Real video](#real-video-spends-credits).
>
> Known flaw: the video model still draws things wrong. In one real run a can's lid came off in
> two pieces, and a 72-credit remake didn't fix it. The planner now looks at the frames and
> redraws the opening picture first, but that fix has only been tested with mocked answers.

## The problem

AI video tools charge per generation, and most generations miss. You write a prompt,
pay, wait, get something that drifted off your idea, and pay again. People on X and
Reddit complain about this more than anything else: wasted credits on bad generations,
and characters or products that change between shots.

Magic Hour has an API, an MCP server and saved workflows, but no agent inside the app
that plans a whole video and protects your credits while it does.

## What it does

| Step | What happens | Screenshot |
|---|---|---|
| **1. Idea** | One input box. Type an idea, press Enter. | [idea](docs/screenshots/1-idea.jpg) |
| **2. Plan** | An LLM writes an editable brief (must show, keep out) and 3 shots. Code validates every answer. You see the forecast, retries included, against your budget. Nothing is spent yet. | [plan](docs/screenshots/2-plan.jpg) |
| **3. Pictures** | Three photos of the main shot. Pick one, and it keeps the subject the same across shots (or upload your own for free). Then one picture of every shot, each of which you can redo. No video is bought until you press "Make the clips". | [photos](docs/screenshots/3-first-frame.jpg), [shot pictures](docs/screenshots/4-pictures.jpg) |
| **4. Drafts + check** | Cheap drafts render onto a canvas. A shot that is fine runs straight to the final video. A vision model checks frames from each draft against the brief. A shot that misses ("the product in use missing") is drawn large, and its line goes through a suggested fix with a price. Nothing re-renders without your click. | [flagged](docs/screenshots/4-drafts-flagged.jpg), [fixed](docs/screenshots/5-fixed.jpg) |
| **5. Final** | Full quality only for approved shots, stitched into one MP4, with a receipt that shows the math: spent, forecast, and credits saved versus rendering everything at full quality. | [final](docs/screenshots/7-final.jpg), [receipt](docs/screenshots/8-receipt.jpg) |
| **6. Change it** | Type what should change ("make their hand shake"). The planner looks at the clips and works out which shot you mean, or you press one. It comes back as an editable prompt with a price, and the new cap if one is needed. Only that shot is remade, then all of them are joined again. A look ("a bit darker") and deleting a shot are free. Every version is kept. | [change a shot](docs/screenshots/9-change-a-shot.jpg) |

<p>
  <img src="docs/screenshots/2-plan.jpg" width="49%" alt="Plan: the brief, three shots and the price, joined by dotted lines">
  <img src="docs/screenshots/4-drafts-flagged.jpg" width="49%" alt="Drafts: the shot that misses the brief is large and orange, its line going through the fix">
</p>
<p>
  <img src="docs/screenshots/5-fixed.jpg" width="49%" alt="Drafts after the fix: the can now pours, and all three shots run to the final video">
  <img src="docs/screenshots/8-receipt.jpg" width="49%" alt="Final video with the credit receipt">
</p>

## The engineering that matters

- **The LLM only plans. Deterministic code controls money.** Every render goes through one
  `SpendGate` that reserves credits before a job is submitted and refuses anything that
  would pass the approved budget.
- **The budget cap is proven, not hoped for.** A Hypothesis state machine
  (`backend/tests/spend/test_gate_stateful.py`) throws random interleavings of submits,
  failures, broken polls, provider overcharges and budget raises at the gate, and checks
  after every single step that spent + reserved never passes the budget. There are also
  tests for concurrent submits and for recovering reservations after a crash.
- **Validated LLM output.** Planner answers are parsed into strict schemas. A bad answer
  retries once, then falls back to a stronger model, then fails with zero credits spent.
- **Keep-on-idea loop.** Idea, then brief, then anchor frame, then per-draft vision check,
  then per-shot fix that rewrites only that shot and is re-priced before it runs.
- **Draft policy with a guarantee.** A shot skips its draft when full quality is cheap
  enough that drafting could not save money, so estimated savings are never negative.
- **Providers behind one interface.** `backend/app/providers/base.py`. A fake provider
  runs tests and demo mode, a Magic Hour provider makes real video; tests never call a paid API.
- **Numbers:** 569 backend tests and 311 frontend tests, `mypy --strict`, ruff, typed
  React. Clean layers: API, services, domain, providers and persistence.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLModel (SQLite), Hypothesis, ffmpeg for stitching.
- **Frontend:** React + TypeScript + Vite.
- **LLMs (optional):** OpenRouter for the planner and the vision check. Without a key it
  uses a scripted fake, so the whole demo runs offline with no keys.

## Run it in 3 commands

You need [uv](https://docs.astral.sh/uv/) and Node.js 20+.

```bash
git clone https://github.com/AABBAASS1/magic-director.git imagine-engine && cd imagine-engine
npm install
npm run dev
```

Open http://localhost:5173. No API keys needed, nothing is charged, nothing leaves your
computer. Full details are below.

## What's next (not built)

1. **Polling that survives restarts.** Today a clip that is rendering when the app stops
   keeps its credits held and stays in the Magic Hour library, but is not picked up again.
2. **Audio.** Clips are requested and joined without sound.
3. **Export.** Generated title, description and tags, and an "Open YouTube Studio" button.

## Later

Out of scope for v1, on purpose:

- Longer videos; long-form editing / timeline.
- Teams: multiple users, shared runs, roles.
- Auto-posting: YouTube upload (needs Google app verification for other users), TikTok upload.
- More recipes beyond Shorts/UGC.
- MCP server.
- Ad / hook variations; full UGC variation batch (8 to 12); public model comparison tool.
- Per-shot plan edits before approval (drop a shot, change its model or length).
- Unapprove a shot before full quality.

---

# Details

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12+ for you)
- Node.js 20 or newer (includes npm)
- ffmpeg is bundled through `imageio-ffmpeg`, so you don't install it yourself.

## Run it (fresh clone)

Copy and paste this whole block (macOS, Linux, or Git Bash on Windows):

```bash
git clone https://github.com/AABBAASS1/magic-director.git imagine-engine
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
needs no API keys. Nothing is charged and nothing leaves your computer.
In demo mode video stays fake even when you add an OpenRouter key (see "Using OpenRouter" below).

### Real video (spends credits)

1. Put these in `.env`: `MAGIC_HOUR_API_KEY=...`, `HOST=127.0.0.1`, `DEFAULT_BUDGET=500`,
   `DEFAULT_FINAL_RESOLUTION=480p`.
2. `npm run precheck` shows your balance and the live price of a 3-shot video, and
   checks your OpenRouter key and models if you set them. It spends nothing.
3. `DEMO_MODE=false npm run dev`, then use the app as usual. The first credit is spent when
   you approve the plan, and a run can never commit more than its budget.

A 3-shot, 12-second video on `ltx-2.5` at 480p is 318 credits (15 for three photos, 15
for the shot pictures, 96 per shot). The Plan screen forecasts 462 because it sets aside credits for re-rolls. The server
refuses to start in this mode unless `HOST` is this computer only, because the app has no login.
Your prompts and the pictures each clip starts from are sent to Magic Hour. Real runs use their own database.

### The demo, A to Z

Open `http://localhost:5173` after `npm run dev`, with no keys set.

1. **Idea.** Type an idea and continue.
2. **Plan.** Read the brief and the 3 shots. Edit the brief (for example add a must-show
   item), save, and watch the price update. Approve the budget.
3. **Pictures.** Three photos of the main shot render (15 credits). Pick one and press "Use
   this photo", or make another, or choose your own photo on the Plan screen. One picture per
   shot follows (15 credits). Redo any of them, then press "Make the clips".
4. **Drafts.** Shot 2 comes back flagged ("the product in use missing"), joined by an orange
   line to a suggested fix. "See prompt" shows the old and new prompt with the changes
   marked. Press "Apply fix 192". The new draft passes the check. Press "Make final".
5. **Final.** Full-quality renders for the approved shots, then download the MP4. Receipt shows
   where every credit went.
6. **Change it.** Type a change (press a shot first to aim it, or to delete it), check the
   prompt and its price, then press Remake. If your Magic Hour balance is too low, the screen
   says so and nothing is bought. In demo mode the remade clip is the same bundled one; a look
   change ("a bit darker") really shows.

### Demo numbers

Every new demo run plans the same 3 shots and forecasts **1,902** credits (15 for three
photos, 15 for the shot pictures and 1,872 for the shots) against a plain full-quality baseline
of **1,974**, so drafts are estimated to save **72**. Uploading your own photo takes 15 away:
1,887 and 1,959. These use the assumed re-roll rate of 0.50. They hold until 10 runs have finished
(`REROLL_MIN_RUNS`); after that, new forecasts use the re-roll rate observed in those
runs (rounded to 2 decimals, as shown on screen), so the numbers change.

### Percentages

Neither the planner nor Magic Hour reports progress, so the percentage is an estimate: finished
jobs, plus how long the current one usually takes. It starts from built-in guesses and then uses
the times recorded on this computer. It never shows 100% before the work is done.

### Upgrading

Stop the app, `git pull`, and start it again. New database columns are added on start, so your
finished videos stay. A change that needs a real migration would stop the start with an error.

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
| `PLANNER_MODEL` | Brief and shot plan | `deepseek/deepseek-v4.1-flash-1214` |
| `SMALL_JOB_MODEL` | Cheap jobs (routing, rewrites) | `deepseek/deepseek-v4.1-flash-1214` |
| `FALLBACK_MODEL` | Used when the first model's answers fail validation twice | `anthropic/claude-sonnet-4.5` |
| `VISION_MODEL` | The on-brief check of each draft | `google/gemini-3.5-flash-lite` |
| `VISION_FALLBACK_MODEL` | Fallback for the vision check | `openai/gpt-4o-mini` |
| `EDIT_MODEL` | Reads a typed change while looking at the video, and checks a redrawn picture | `anthropic/claude-sonnet-5.6` |
| `LOOK_TAKES` | Photos of the main shot to pick from, 1 to 3 | `3` |
| `SHOT_PREVIEWS` | A picture of every shot before any video | `true` |
| `ANCHOR_MAX_UPLOAD_MB` | Largest uploaded anchor photo (PNG or JPEG) | `10` |

OpenRouter retires models over time. `npm run precheck` tells you if your key or one of these
models no longer works.

**Exactly what is sent to OpenRouter:**

- your idea text;
- the brief (subject, setting, style, hook, must-show and avoid items);
- the shot prompts, when a shot is rewritten;
- the feedback text you type, or the "missing" note from the check when you accept a
  suggested fix;
- for the vision check, 3 JPEG frames (start, middle, end, longest side 768 px) from each
  draft clip, with the brief items they are checked against;
- when you change the finished video, the change you typed, and 3 frames (longest side 512 px)
  of each clip it may be about;
- when a shot's opening picture is redrawn, the old and the new picture. If you uploaded your
  own photo, the old picture can be that photo.

Nothing else is sent: no API keys and no video files. Don't paste
anything into the idea or feedback boxes that you wouldn't send to a third-party LLM
provider. LLM cost is US dollars (shown in the receipt) and is kept apart from Magic Hour
credits.

If a model's answer fails validation, the call retries once, then tries the fallback, then
fails with zero credits spent. If the vision check cannot answer, the shot shows "Not checked"
and can still be approved.

## Known limits

- SQLite only. The anchor job uses a sentinel `shot_id` (`"anchor"`), and some enum columns
  have fixed lengths; both would need a migration on Postgres.
- `SpendGate` holds a run's in-process lock during each call to the provider (not a database
  transaction, and not between polls). With real video, raising that run's budget can
  therefore wait for a submit or a download to finish.
