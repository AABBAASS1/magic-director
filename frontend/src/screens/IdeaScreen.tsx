import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ApiError, createRun, getPlanning, listRuns, newRunId } from "../api/client";
import type { RunOut, RunSummary } from "../api/types";
import { Canvas, CanvasColumn, FinalGhost, Ghosts } from "../components/Canvas";
import { Progress } from "../components/Progress";
import { fanWires } from "../lib/wire";
import { STATUS_LABELS } from "../layout/runContext";
import { formatCredits } from "../lib/format";
import { runStepPath } from "../steps";
import "./IdeaScreen.css";

/** The backend refuses longer ideas (422); the field stops there so it never gets one. */
const MAX_IDEA_CHARS = 4000;
/** The count only matters near the limit, so it appears past 80% of it. */
const SHOW_COUNT_AFTER = MAX_IDEA_CHARS * 0.8;

/** Starting points that show what a Short idea looks like; one click fills the box. */
const EXAMPLE_IDEAS = [
  { label: "Cold-brew UGC ad", idea: "A 15-second ad for a cold-brew can, filmed like a handheld UGC clip" },
  { label: "Earbuds unboxing", idea: "A 20-second unboxing of wireless earbuds for TikTok" },
  { label: "Phone stand demo", idea: "A product demo Short for a foldable phone stand" },
];

/** An idea the planner routed elsewhere: the user's words and the Short it suggests. */
interface ComingSoon {
  idea: string;
  suggestion: string | null;
}

/**
 * Step 1: one idea in, one planned run out. Planning costs no credits, so this screen
 * has no money on it; the Plan screen is where spending is priced and approved.
 *
 * An idea outside v1 (a documentary, a podcast) comes back COMING_SOON with a Short the
 * planner suggests instead; one click plans that suggestion.
 *
 * `failed` is the same board after the planner failed: why, and the idea still in the box
 * to change or send again.
 */
export function IdeaScreen({ failed }: { failed?: { idea: string; reason: string } }) {
  const navigate = useNavigate();
  const [idea, setIdea] = useState(failed?.idea ?? "");
  const [busy, setBusy] = useState(false);
  // The idea being planned now, and how far the planner is with it.
  const [planning, setPlanning] = useState<string | null>(null);
  const percent = usePlanningPercent(busy ? planning : null);
  const [error, setError] = useState<string | null>(null);
  const [comingSoon, setComingSoon] = useState<ComingSoon | null>(null);
  // State updates land on the next render; the ref blocks a second press before that.
  const planSent = useRef(false);
  const comingSoonHeading = useRef<HTMLHeadingElement>(null);

  const canSubmit = idea.trim().length > 0 && !busy;
  const showCount = idea.length > SHOW_COUNT_AFTER;

  // Move focus to the coming-soon answer, so keyboard and screen reader users land on it.
  useEffect(() => {
    if (comingSoon) comingSoonHeading.current?.focus();
  }, [comingSoon]);

  async function plan(text: string) {
    if (planSent.current) return;
    planSent.current = true;
    setBusy(true);
    setError(null);
    try {
      const id = newRunId();
      setPlanning(id);
      const run: RunOut = await createRun(text, id);
      if (run.status === "COMING_SOON") {
        setComingSoon({ idea: run.idea, suggestion: run.coming_soon_suggestion || null });
        setBusy(false);
        planSent.current = false;
        return;
      }
      navigate(`/runs/${run.id}/plan`);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Could not reach the server. Check that the backend is running, then try again.",
      );
      setBusy(false);
      planSent.current = false;
    }
  }

  function changeIdea(text: string) {
    setIdea(text);
    // The suggestion answered the old words; once they change it no longer applies.
    setComingSoon(null);
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (canSubmit) void plan(idea);
  }

  // A message box: Enter plans, Shift+Enter adds a line. While an input method is
  // composing (Japanese, Chinese), Enter confirms the composition instead.
  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    onSubmit(event);
  }

  return (
    <div className="idea">
      <Canvas layout="idea" wires={fanWires("idea", 3, "waiting")}>
        <CanvasColumn>
          <h1 className="idea__headline">
            {failed ? "The plan didn't work" : "Stop paying for bad generations."}
          </h1>
          {failed && (
            <p className="screen__error" role="alert">
              {failed.reason}
            </p>
          )}

          <form className="idea__form" onSubmit={onSubmit} noValidate>
            {/* A real label for screen readers; the placeholder says it on screen. */}
            <label htmlFor="idea-text" className="visually-hidden">
              What do you want to make?
            </label>
            <div className="node idea__box" data-node="idea">
              <textarea
                id="idea-text"
                className="idea__text"
                rows={3}
                maxLength={MAX_IDEA_CHARS}
                value={idea}
                placeholder="A 15-second Short about…"
                onChange={(event) => changeIdea(event.target.value)}
                onKeyDown={onKeyDown}
                aria-keyshortcuts="Enter"
                aria-describedby={showCount ? "idea-count" : undefined}
              />
              <button
                type="submit"
                // While a suggestion is on screen, it is the main way on; this steps back.
                className={`idea__send ${comingSoon ? "button" : "button button--primary"}`}
                disabled={!canSubmit}
                aria-busy={busy}
              >
                {busy ? "Planning…" : failed ? "Try again" : "Plan it"}
              </button>
            </div>
            {showCount && (
              <span className="field__hint idea__count" id="idea-count">
                <span className="num">{idea.length.toLocaleString("en-US")}</span> of 4,000 characters
              </span>
            )}
            {busy && <Progress percent={percent} label="Planning" />}
            {!failed && !busy && (
              <ul className="idea__example-list" aria-label="Example ideas">
                {EXAMPLE_IDEAS.map((example) => (
                  <li key={example.label}>
                    <button
                      type="button"
                      className="idea__example"
                      aria-label={`Use example: ${example.idea}`}
                      title={example.idea}
                      onClick={() => changeIdea(example.idea)}
                    >
                      {example.label}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </form>

          {error && (
            <p className="screen__error" role="alert">
              The idea was not planned: {error}
            </p>
          )}

          {comingSoon && (
            <section className="node idea__coming-soon" aria-labelledby="coming-soon-title">
              <h2
                id="coming-soon-title"
                className="idea__coming-soon-title"
                tabIndex={-1}
                ref={comingSoonHeading}
              >
                That format is coming soon
              </h2>
              <p>
                Imagine Engine makes Shorts for now, and &ldquo;{comingSoon.idea}&rdquo; needs a
                longer format.
                {comingSoon.suggestion ? " Here is a Short it can make today:" : ""}
              </p>
              {comingSoon.suggestion ? (
                <>
                  <p className="idea__suggestion">{comingSoon.suggestion}</p>
                  <div>
                    <button
                      type="button"
                      className="button button--primary"
                      disabled={busy}
                      aria-busy={busy}
                      onClick={() => void plan(comingSoon.suggestion ?? "")}
                    >
                      Make this Short instead
                    </button>
                  </div>
                </>
              ) : (
                <p>No Short suggestion came back; edit the idea and plan it again.</p>
              )}
            </section>
          )}
          {!failed && <RecentRuns />}
        </CanvasColumn>
        <Ghosts shots={3} busy={busy} />
        <FinalGhost />
      </Canvas>
    </div>
  );
}

const PLANNING_POLL_MS = 1000;

/** The backend's estimate for the idea being planned, read every second; 0 until it answers. */
function usePlanningPercent(id: string | null): number {
  const [seen, setSeen] = useState<{ id: string; percent: number } | null>(null);
  useEffect(() => {
    if (id === null) return;
    const timer = setInterval(() => {
      getPlanning(id)
        .then(({ percent }) =>
          setSeen((old) => ({ id, percent: Math.max(percent, old?.id === id ? old.percent : 0) })),
        )
        // Not started yet, or just finished: keep the last figure.
        .catch(() => {});
    }, PLANNING_POLL_MS);
    return () => clearInterval(timer);
  }, [id]);
  return seen !== null && seen.id === id ? seen.percent : 0;
}

type RecentState = { kind: "loading" } | { kind: "loaded"; runs: RunSummary[] } | { kind: "failed" };

/** Earlier runs, newest first, each linked to the step its work is on. */
function RecentRuns() {
  const [state, setState] = useState<RecentState>({ kind: "loading" });
  const { hash } = useLocation();
  const section = useRef<HTMLElement>(null);

  // "/#recent" (from an unknown run's page) lands here once the list has loaded.
  useEffect(() => {
    if (hash === "#recent" && state.kind !== "loading") section.current?.scrollIntoView();
  }, [hash, state.kind]);

  useEffect(() => {
    let active = true;
    listRuns()
      .then((runs) => {
        if (active) setState({ kind: "loaded", runs });
      })
      .catch(() => {
        if (active) setState({ kind: "failed" });
      });
    return () => {
      active = false;
    };
  }, []);

  // Nothing to list on a first visit: the section appears once there is a run.
  if (state.kind === "loaded" && state.runs.length === 0) return null;
  const count = state.kind === "loaded" ? state.runs.length : null;

  return (
    <section ref={section} id="recent" className="recent" aria-labelledby="recent-title">
      {/* Closed by default, so the idea box stays the one thing on the page. */}
      <details className="recent__fold" open={hash === "#recent" || undefined}>
        <summary className="recent__summary">
          <h2 id="recent-title" className="recent__title">
            Recent runs
          </h2>
          {count !== null && <span className="recent__count num">{count}</span>}
          <svg className="recent__chevron" viewBox="0 0 12 12" aria-hidden="true">
            <path d="M3 4.5 6 7.5l3-3" />
          </svg>
        </summary>
        {state.kind === "loading" && <p className="field__hint">Loading…</p>}
        {state.kind === "failed" && (
          <p className="field__hint">Could not load them. Reload to try again.</p>
        )}
        {state.kind === "loaded" && (
          <ul className="recent__list" aria-labelledby="recent-title">
            {state.runs.map((run) => (
              <li key={run.id} className="recent__item">
                <Link to={runStepPath(run.id, run.status)} className="recent__idea">
                  {run.idea}
                </Link>
                <span className="recent__meta">
                  {STATUS_LABELS[run.status]} · <span className="num">{formatCredits(run.spent)}</span>{" "}
                  spent
                </span>
              </li>
            ))}
          </ul>
        )}
      </details>
    </section>
  );
}
