# magic-director

> Name is a placeholder and will be renamed.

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
  "Open YouTube Studio" with an AI-written title, description and tags
  (no YouTube API in v1 — it opens Studio and hands over the text).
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
- Output: download, or open YouTube Studio with generated title / description / tags.

## Later

- Longer videos (beyond short-form).
- Teams: multiple users, shared runs, roles.
- Auto-posting via the YouTube API (and other platforms).
- More recipes beyond Shorts/UGC.

## Setup

```bash
cp .env.example .env   # then fill in MAGIC_HOUR_API_KEY
```

No application code yet — scaffolding only.
