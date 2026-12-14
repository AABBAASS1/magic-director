import { Link } from "react-router-dom";
import type { RunOut } from "../api/types";
import { type NextAction, nowNext } from "../lib/stage";
import type { StepSlug } from "../steps";
import "./NowNextBar.css";

/**
 * The run's status line under the top bar, on every run screen: what is happening now
 * (with a live dot while the backend works) and the one thing you do next.
 *
 * It never adds a second primary: when the screen already has its primary action, the
 * bar's "Next" points at it (moves focus there and scrolls it into view); when the screen
 * has none (you are on another step than the run's), the bar's link is the primary.
 */
export function NowNextBar({ run, here }: { run: RunOut; here: StepSlug }) {
  const { activity, now, next } = nowNext(run, here);
  const nowWord = activity === "done" ? "Done" : "Now";

  return (
    <section className={`nownext nownext--${activity}`} aria-label="Now and next">
      <div className="nownext__now">
        <span className="nownext__light" aria-hidden="true" />
        <p className="nownext__text" aria-live="polite">
          <span className="nownext__key">{nowWord}</span>
          {/* "Done: your video is ready" already starts with the word. */}
          <span className="nownext__value">{withoutKey(now)}</span>
        </p>
      </div>
      <div className="nownext__next">
        <span className="nownext__key">Next</span>
        <NextControl runId={run.id} next={next} />
      </div>
    </section>
  );
}

function NextControl({ runId, next }: { runId: string; next: NextAction }) {
  if (next.kind === "go") {
    const to = next.to === "new" ? "/" : `/runs/${encodeURIComponent(runId)}/${next.to}`;
    return (
      <Link to={to} className="button button--primary nownext__go">
        {next.label}
      </Link>
    );
  }
  if (next.kind === "focus") {
    return (
      <button type="button" className="nownext__point" onClick={() => pointAt(next.target)}>
        {next.label}
        <svg className="nownext__arrow" viewBox="0 0 12 12" aria-hidden="true">
          <path d="M6 2.5v7M2.8 6.6 6 9.6l3.2-3" />
        </svg>
      </button>
    );
  }
  return <span className="nownext__value">{next.label}</span>;
}

/** Scroll the screen's own primary into view and give it focus (the first enabled control). */
function pointAt(target: string) {
  const element = document.getElementById(target);
  if (!element) return;
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  element.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
  const control =
    element.matches("button, a, input")
      ? element
      : element.querySelector<HTMLElement>(
          "button.button--primary:not(:disabled), button:not(:disabled), input:not(:disabled), a[href]",
        );
  (control ?? element).focus({ preventScroll: true });
}

/** "Done: your video is ready" already has its key beside it: show "Your video is ready". */
function withoutKey(now: string): string {
  const rest = now.replace(/^Done: /, "");
  return rest === now ? now : rest.charAt(0).toUpperCase() + rest.slice(1);
}
