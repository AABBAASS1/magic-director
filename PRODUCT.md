# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React (Vite + TypeScript) frontend over a FastAPI + SQLModel backend, per CLAUDE.md. Desktop browser first. The app runs on a separate machine on the owner's LAN and is opened from another computer's browser.

## Users

- **Primary audience for v1 (confirmed in the spec):** Magic Hour decision-makers judging whether this pipeline belongs inside their product as its in-app agent. They watch a demo or run it themselves in demo mode, and they check the credit numbers by hand.
- **End user the pipeline serves:** a creator or marketer making short vertical video (YouTube Shorts, UGC-style ads) on Magic Hour credits. They arrive with an idea, want a finished Short, and are anxious about wasting credits on re-rolls.

## Product Purpose

Imagine Engine is a credit-smart AI video agent. It plans before it spends: it turns one idea into a shot plan, forecasts the credits (including likely re-rolls), waits for an explicit approval, renders cheap drafts only where a draft can pay off, renders full quality only for approved shots, and shows credits predicted, spent and saved for every run. Success: a full Short is made without ever exceeding the approved budget, and every savings number can be checked by hand.

## Positioning

The only Magic Hour agent whose spending is enforced by tested code, not by the LLM: a hard budget cap, a per-shot draft policy that skips drafts which can't pay off, and an itemized, formula-visible savings tally that is honest even when the number is zero or negative.

## Operating Context

A five-step run: Idea → Plan + cost → Drafts → Final → Export. One persisted Run carries the whole flow. Every screen shows the credits tally (predicted, spent, saved, remaining budget, baseline formula). Demo mode runs with fake providers and no API keys and must be clearly labelled. Runs can pause at the budget cap and resume after an explicit, logged budget raise.

## Capabilities and Constraints

- Phase 1 (current): demo mode only (fake planner, fake video provider, real ffmpeg assembly), Download MP4 only. Real OpenRouter planner is Phase 2, real Magic Hour renders Phase 3, drift checks Phase 4, presets / comparison / YouTube Phase 5.
- Terminology: run, shot, draft, "full quality, draft skipped", re-roll, budget, hard cap, tally, baseline, drafts caught, estimate vs actual, assumption vs observed re-roll rate.
- Credits are integers; formulas are shown verbatim from the backend.
- Single user, local, no auth.

## Brand Commitments

- Name: **Imagine Engine** (repo name `magic-director` kept for now).
- Never copy Higgsfield's name, visuals or copy; Supercomputer is a behavioural reference only.
- Must not look AI-generated.
- Pending: the owner will supply UI reference material later; it becomes binding when it arrives.

## Evidence on Hand

- Real Magic Hour per-second rates (docs.magichour.ai models page, retrieved 2026-12-12) in `backend/app/catalog/catalog.json`.
- Demo numbers pinned by tests: forecast total 1,877 (1,872 with an uploaded anchor photo), baseline 1,949 (1,944), drafts caught estimate 72; a run regenerating the drafted shot once shows 336 actual; a run with no regenerations shows −192 actual.
- No testimonials, user counts, or real savings history exist; do not fabricate any.

## Product Principles

1. Money is shown, never hidden: every credit number comes with its formula and its basis (estimate or actual, assumption or observed).
2. Nothing is spent without an explicit approval, and the cap is never exceeded.
3. Honest over flattering: zero or negative savings are displayed as they are.
4. The human stays in the loop at each paid step.

## Accessibility & Inclusion

Keyboard-operable flow, visible focus, labelled controls, sufficient contrast, accessible video controls (spec §9.4).
