import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useMatch } from "react-router-dom";
import { getHealth } from "../api/client";
import type { Health, RunStatus } from "../api/types";
import { STEPS, runStepSlug } from "../steps";
import "./Shell.css";

/**
 * The frame around every screen: product name, the five-step run nav and the demo-mode
 * chip. Asks /api/health once so the chip reflects the backend, not a build flag.
 */
export function Shell() {
  const [health, setHealth] = useState<Health | null>(null);
  // The open run's status, reported by RunLayout, so the step nav can say what is next.
  const [runStatus, setRunStatus] = useState<RunStatus | null>(null);
  const demoMode = health?.demo_mode ?? false;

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
      <a href="#work" className="skip-link">
        Skip to work area
      </a>
      <header className="topbar">
        <div className="topbar__inner">
          <Link to="/" className="topbar__name">
            <span className="topbar__mark" aria-hidden="true" />
            Imagine Engine
          </Link>
          <StepNav runStatus={runStatus} />
          {demoMode && (
            // The meaning is in the words, not a tooltip; narrow screens show "Demo" and
            // keep the full sentence for screen readers.
            <span className="topbar__demo pill">
              <span className="topbar__demo-long">Demo: nothing is charged</span>
              <span className="topbar__demo-short" aria-hidden="true">
                Demo
              </span>
            </span>
          )}
        </div>
      </header>
      <Outlet context={{ health, setRunStatus } satisfies ShellContext} />
    </div>
  );
}

/** What the Shell shares with the layouts inside it: the backend's health answer. */
export interface ShellContext {
  /** null until /api/health has answered (or if it never does). */
  health: Health | null;
  /** RunLayout reports the open run's status here (null when no run is open). */
  setRunStatus: (status: RunStatus | null) => void;
}

/**
 * Plain tabs for the run's steps, answering "where am I, and where next?": the current
 * step is a raised white pill, the step where the run's work waits carries a blue "next" mark,
 * and steps the run has not reached yet are dimmed. Before a run exists only Idea leads
 * anywhere; the others are plain text, not controls, so they carry no disabled state.
 */
function StepNav({ runStatus }: { runStatus: RunStatus | null }) {
  const runMatch = useMatch("/runs/:id/*");
  const runId = runMatch?.params.id;
  const onIdea = useMatch("/") !== null;
  const currentSlug = onIdea ? "idea" : runMatch?.params["*"]?.split("/")[0];
  // A finished run has no next step: every step is reachable and nothing waits.
  const finished = runStatus === "FINAL_READY";
  const workSlug = runId && runStatus && !finished ? runStepSlug(runStatus) : null;
  const workIndex = STEPS.findIndex((step) => step.slug === workSlug);

  return (
    <nav className="steps" aria-label="Run steps">
      <ol className="steps__list">
        {STEPS.map((step, index) => {
          if (step.slug === "idea") {
            return (
              <li key={step.slug}>
                <Link to="/" className="steps__item" aria-current={onIdea ? "page" : undefined}>
                  {step.label}
                </Link>
              </li>
            );
          }
          if (!runId) {
            return (
              <li key={step.slug}>
                <span className="steps__item steps__item--unavailable">{step.label}</span>
              </li>
            );
          }
          const isNext = step.slug === workSlug && step.slug !== currentSlug;
          const later = workIndex >= 0 && index > workIndex;
          return (
            <li key={step.slug}>
              <NavLink
                to={`/runs/${runId}/${step.slug}`}
                className={`steps__item${later ? " steps__item--later" : ""}`}
              >
                {step.label}
                {isNext && (
                  <>
                    <span className="steps__next" aria-hidden="true" />
                    <span className="visually-hidden">, next</span>
                  </>
                )}
              </NavLink>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
