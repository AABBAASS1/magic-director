import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useMatch } from "react-router-dom";
import { getHealth } from "../api/client";
import type { Health, RunStatus } from "../api/types";
import { type StepState, stepStates } from "../lib/stage";
import { STEPS, type StepSlug } from "../steps";
import { Ambient } from "./Ambient";
import "./Shell.css";

/**
 * The frame around every screen: product name, the five-step run nav and the concept label and
 * the demo-mode chip. Asks /api/health once so the chip reflects the backend, not a build flag.
 */
export function Shell() {
  const [health, setHealth] = useState<Health | null>(null);
  // The open run's status and step, reported by RunLayout, so the step nav shows progress.
  const [runStage, setRunStage] = useState<RunStage | null>(null);
  const demoMode = health?.demo_mode ?? false;
  const realPlanner = health?.real_planner ?? false;

  useEffect(() => {
    let active = true;
    getHealth()
      .then((answer) => {
        if (active) setHealth(answer);
      })
      .catch(() => {
        // No chip is the safe default; the screens report a backend that is down.
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="shell">
      <Ambient working={Boolean(runStage?.working)} />
      <a href="#work" className="skip-link">
        Skip to work area
      </a>
      <header className="topbar">
        <div className="topbar__inner">
          <Link to="/" className="topbar__name">
            <span className="topbar__mark" aria-hidden="true" />
            <span className="topbar__wordmark">Imagine Engine</span>
          </Link>
          <StepNav runStage={runStage} />
          <div className="topbar__tags">
            {/* Says what this is, in words: a concept for Magic Hour, not its product or logo. */}
            <span className="topbar__tag topbar__concept pill">Concept for Magic Hour</span>
            {demoMode && (
              // The meaning is in the words, not a tooltip; narrow screens show "Demo" and
              // keep the full sentence for screen readers.
              <span className="topbar__tag topbar__demo pill">
                <span className="topbar__demo-long">
                  {realPlanner ? "Real planner, demo videos" : "Demo: nothing is charged"}
                </span>
                <span className="topbar__demo-short" aria-hidden="true">
                  Demo
                </span>
              </span>
            )}
          </div>
        </div>
      </header>
      <Outlet context={{ health, setRunStage } satisfies ShellContext} />
    </div>
  );
}

/** What the Shell shares with the layouts inside it: the backend's health answer. */
export interface ShellContext {
  /** null until /api/health has answered (or if it never does). */
  health: Health | null;
  /** RunLayout reports the open run's status and step here (null when no run is open). */
  setRunStage: (stage: RunStage | null) => void;
}

/** Where the open run is: its status and the step its work is on (see stageOf). */
export interface RunStage {
  status: RunStatus;
  stage: StepSlug;
  /** True while the backend renders, so the current step's dot can pulse. */
  working: boolean;
}

/** Spoken after each step's name, so the check and dot are not the only signal. */
const STATE_WORDS: Record<StepState, string> = {
  done: ", done",
  current: ", now",
  upcoming: "",
};

/** A check drawn as two rounded strokes, the same weight as the chevrons. */
function Check() {
  return (
    <svg className="steps__check" viewBox="0 0 12 12" aria-hidden="true">
      <path d="M2.5 6.4 4.9 8.7 9.5 3.6" />
    </svg>
  );
}

/**
 * The run's steps as pill tabs, answering "where am I, and how far along?": steps done
 * carry a check, the step where the run's work is now is blue with a dot (it pulses while
 * the backend works), later steps are dimmed but named, and the step you are looking at is
 * the raised glass pill. Before a run exists only Idea leads anywhere; the others are plain
 * text, not controls.
 */
function StepNav({ runStage }: { runStage: RunStage | null }) {
  const runMatch = useMatch("/runs/:id/*");
  const runId = runMatch?.params.id;
  const onIdea = useMatch("/") !== null;
  const states = stepStates(runId ? runStage : null);

  return (
    <nav className="steps" aria-label="Run steps">
      <ol className="steps__list">
        {STEPS.map((step) => {
          const state = states[step.slug];
          const pulse = state === "current" && runStage?.working && runId;
          const className = `steps__item steps__item--${state}${pulse ? " steps__item--working" : ""}`;
          const content = (
            <>
              {state === "done" && <Check />}
              {state === "current" && <span className="steps__dot" aria-hidden="true" />}
              {step.label}
              {STATE_WORDS[state] && <span className="visually-hidden">{STATE_WORDS[state]}</span>}
            </>
          );
          if (step.slug === "idea") {
            return (
              <li key={step.slug}>
                <Link to="/" className={className} aria-current={onIdea ? "page" : undefined}>
                  {content}
                </Link>
              </li>
            );
          }
          if (!runId) {
            return (
              <li key={step.slug}>
                <span className={`${className} steps__item--unavailable`}>{content}</span>
              </li>
            );
          }
          return (
            <li key={step.slug}>
              <NavLink to={`/runs/${runId}/${step.slug}`} className={className}>
                {content}
              </NavLink>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
