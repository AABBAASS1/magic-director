# CLAUDE.md

Working rules for this repo. The product description and v1 scope live in `README.md`.

## Workflow (every feature, no skipped steps)

1. `superpowers:brainstorming`, to agree on what we're building.
2. `/requirement-writer`, to save the spec in `docs/specs/`.
3. `superpowers:writing-plans`, to write the implementation plan.
4. Build with TDD: write the failing test first, then the code.

If a step hasn't happened yet, do that step first. Don't jump ahead to code.

## Scope discipline

- v1 is **one deep recipe: Shorts/UGC**. Depth over breadth.
- Push back on any feature outside v1 scope. Add it to the **Later** list in
  `README.md` instead of building it.
- Already on the Later list: longer videos, teams, auto-posting, more recipes, an MCP server.

## Product guardrails

- **The LLM only plans.** Tested, deterministic code controls spending. It can never go
  over the budget the user approved, and a test must prove that.
- **Providers sit behind one interface:**
  - Magic Hour API is the main path, including its own pipelines (face swap, lip sync,
    UGC ads).
  - Base-model providers can be swapped in.
  - A fake provider handles tests and demo mode. Tests never call a paid API.
- **Never copy Higgsfield's** name, visuals or copy. Supercomputer is a reference for
  behavior only.

## Stack

- **Backend:** FastAPI + SQLModel. Clean layers (API → services → domain → providers /
  persistence). Fully typed and tested.
- **Frontend:** React.

## UI

- UI follows the `impeccable` skill.
- Run `/impeccable critique` before calling any UI done. It must not look AI-generated.
- Verify UI in a real browser with the Playwright MCP before saying it works.

## Dev environment

The app runs on a separate, more powerful computer, not this MacBook. Keep setup portable:

- The README has step-by-step run instructions.
- `.env.example` lists every variable (no secrets committed).
- One command starts both backend and frontend.
- Servers bind to `0.0.0.0` with ports set by env vars.
- No machine-specific absolute paths.
