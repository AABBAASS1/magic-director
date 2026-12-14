import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ApiError, createRun, listRuns } from "../api/client";
import type { RunOut, RunSummary } from "../api/types";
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
  "A 15-second ad for a cold-brew can, filmed like a handheld UGC clip",
  "A 20-second unboxing of wireless earbuds for TikTok",
  "A product demo Short for a foldable phone stand",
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
 */
export function IdeaScreen() {
  const navigate = useNavigate();
  const [idea, setIdea] = useState("");
  const [busy, setBusy] = useState(false);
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
      const run: RunOut = await createRun(text);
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
      <RecentRuns />

      <div className="idea__center">
        <header className="idea__hero">
          <h1 className="idea__headline">Stop paying for bad generations.</h1>
          <p className="idea__lead" id="idea-hint">
            Make 9:16 Shorts and UGC ads from one idea. See the cost first, check cheap drafts,
            then make the real video.
          </p>
        </header>

        {error && (
          <p className="screen__error" role="alert">
            The idea was not planned: {error}
          </p>
        )}

        {comingSoon && (
          <section className="card idea__coming-soon" aria-labelledby="coming-soon-title">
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
      </div>

      {/* The one control on the page, docked at the bottom like a message box. */}
      <form className="idea__dock" onSubmit={onSubmit} noValidate>
        <label htmlFor="idea-text" className="idea__label">
          What do you want to make?
        </label>
        <div className="idea__pill">
          <textarea
            id="idea-text"
            className="idea__text"
            rows={1}
            maxLength={MAX_IDEA_CHARS}
            value={idea}
            placeholder="A 15-second Short about…"
            onChange={(event) => changeIdea(event.target.value)}
            onKeyDown={onKeyDown}
            aria-keyshortcuts="Enter"
            aria-describedby={showCount ? "idea-hint idea-count" : "idea-hint"}
          />
          <button
            type="submit"
            // While a suggestion is on screen, it is the main way on; this steps back.
            className={`idea__send ${comingSoon ? "button" : "button button--primary"}`}
            disabled={!canSubmit}
            aria-busy={busy}
          >
            {busy ? "Planning…" : "Plan it"}
            <svg className="idea__arrow" viewBox="0 0 16 16" aria-hidden="true">
              <path d="M8 13V3M3.5 7.5 8 3l4.5 4.5" />
            </svg>
          </button>
        </div>
        {showCount && (
          <span className="field__hint idea__count" id="idea-count">
            <span className="num">{idea.length.toLocaleString("en-US")}</span> of 4,000 characters
          </span>
        )}
        <ul className="idea__example-list" aria-label="Example ideas">
          {EXAMPLE_IDEAS.map((example) => (
            <li key={example}>
              <button
                type="button"
                className="idea__example"
                aria-label={`Use example: ${example}`}
                onClick={() => changeIdea(example)}
              >
                {example}
              </button>
            </li>
          ))}
        </ul>
      </form>
    </div>
  );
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

  return (
    <section ref={section} id="recent" className="recent" aria-labelledby="recent-title">
      <h2 id="recent-title" className="recent__title">
        Recent runs
      </h2>
      {state.kind === "loading" && <p className="field__hint">Loading recent runs…</p>}
      {state.kind === "failed" && (
        <p className="field__hint">
          Recent runs could not be loaded. They are still saved; reload the page to try again.
        </p>
      )}
      {state.kind === "loaded" && (
        <ul className="recent__list" aria-labelledby="recent-title">
          {state.runs.map((run) => (
            <li key={run.id} className="recent__item">
              <Link to={runStepPath(run.id, run.status)} className="recent__idea">
                {run.idea}
              </Link>
              <span className="recent__status pill">{STATUS_LABELS[run.status]}</span>
              <span className="recent__spend">
                <span className="num">{formatCredits(run.spent)}</span> of{" "}
                <span className="num">{formatCredits(run.budget)}</span> credits spent
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
