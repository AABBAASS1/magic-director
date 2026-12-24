import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useMatch } from "react-router-dom";
import { getHealth } from "../api/client";
import type { Health, RunStatus } from "../api/types";
import { type StepState, stepStates } from "../lib/stage";
import { STEPS, type StepSlug } from "../steps";
import { Ambient } from "./Ambient";
import "./Shell.css";

/**
 * The frame around every screen: the name, what this is (a concept, in demo mode), and the
 * steps of the open run. Asks /api/health once so the demo label reflects the backend.
 */
export function Shell() {
  const [health, setHealth] = useState<Health | null>(null);
  // The open run's status and step, reported by RunLayout, so the step nav shows progress.
  const [runStage, setRunStage] = useState<RunStage | null>(null);
  const demoMode = health?.demo_mode ?? false;
  const realPlanner = health?.real_planner ?? false;
  const onIdea = useMatch("/") !== null;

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
      {/* The dusk is the front door's; on a run the clips are the only colour. */}
      {onIdea && <Ambient />}
      <a href="#work" className="skip-link">
        Skip to work area
      </a>
      <header className="topbar">
        <div className="topbar__inner">
          <Link to="/" className="topbar__name">
            Imagine Engine
          </Link>
          {/* Says what this is, in words: a concept for Magic Hour, not its product or logo. */}
          <p className="topbar__about">
            Concept for Magic Hour
            {demoMode && (
              <>
                {" · "}
                {realPlanner ? "demo videos" : "demo"}
                <span className="visually-hidden">, nothing is charged</span>
              </>
            )}
          </p>
          <StepNav runStage={runStage} />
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
  /** True while the backend renders, for the step nav's status. */
  working: boolean;
}

/** Spoken after each step's name, so colour is not the only signal. */
const STATE_WORDS: Record<StepState, string> = {
  done: ", done",
  current: ", now",
  upcoming: "",
};

/**
 * The open run's steps, as plain words: the one on screen is underlined, the ones not
 * reached are faint. Before a run exists there is nowhere to go, so there is no nav.
 */
function StepNav({ runStage }: { runStage: RunStage | null }) {
  const runId = useMatch("/runs/:id/*")?.params.id;
  if (!runId) return null;
  const states = stepStates(runStage);

  return (
    <nav className="steps" aria-label="Run steps">
      <ol className="steps__list">
        {STEPS.map((step) => {
          const state = states[step.slug];
          return (
            <li key={step.slug}>
              <NavLink
                to={step.slug === "idea" ? "/" : `/runs/${runId}/${step.slug}`}
                end={step.slug === "idea"}
                className={`steps__item steps__item--${state}`}
              >
                {step.label}
                {STATE_WORDS[state] && <span className="visually-hidden">{STATE_WORDS[state]}</span>}
              </NavLink>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
