import { type ReactNode, useEffect } from "react";
import { Link, Navigate, Outlet, useMatch, useOutletContext, useParams } from "react-router-dom";
import { TallySummary } from "../components/TallySummary";
import { useMonthlyCredits } from "../hooks/useMonthlyCredits";
import { useRun } from "../hooks/useRun";
import { nowNext, planFailed, stageOf } from "../lib/stage";
import { STEPS, type StepSlug } from "../steps";
import type { RunContext } from "./runContext";
import type { ShellContext } from "./Shell";
import "./Layouts.css";

/** One column: the credits line on top (it opens for the detail), then the step's work. */
function Workspace({ rail, children }: { rail?: ReactNode; children: ReactNode }) {
  return (
    <div className={rail ? "workspace" : "workspace workspace--solo"}>
      {rail && (
        <aside className="workspace__rail" aria-label="Credits tally">
          {rail}
        </aside>
      )}
      {/* The skip link's target; tabIndex lets it take focus without being a tab stop. */}
      <main className="workspace__main" id="work" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}

function RailMessage({ children }: { children: ReactNode }) {
  return <div className="rail-message">{children}</div>;
}

/**
 * The front door: one task and nothing else. No run exists yet, so there is nothing to
 * tally; money first appears on the Plan step, where it is priced and approved.
 */
export function IdeaLayout() {
  return (
    <Workspace>
      <Outlet />
    </Workspace>
  );
}

/** Loads the run named in the URL once and shares it with every step screen. */
export function RunLayout() {
  const { id = "" } = useParams();
  const { run, error, refresh } = useRun(id);
  const [monthlyCredits, setMonthlyCredits] = useMonthlyCredits();
  // Tell the step nav where this run's work is, so it can show progress.
  const setRunStage = useOutletContext<ShellContext | undefined>()?.setRunStage;
  const status = run?.status ?? null;
  const stage = run ? stageOf(run) : null;
  const working = status === "DRAFTING" || status === "FINALIZING" || run?.edit?.status === "rendering";
  useEffect(() => {
    setRunStage?.(
      status && stage
        ? { status, stage, working }
        : null,
    );
    return () => setRunStage?.(null);
  }, [setRunStage, status, stage, working]);
  // The step being looked at, from the URL (the bar words its "Next" from here).
  const segment = useMatch("/runs/:id/:step")?.params.step;
  const here: StepSlug = STEPS.find((step) => step.slug === segment)?.slug ?? "plan";

  if (error && !run && error.status === 404) {
    return (
      <Workspace>
        <div className="screen">
          <h1 className="screen__title">Run not found</h1>
          <p>This run doesn't exist or was deleted.</p>
          <p>
            <Link to="/#recent">See your recent runs</Link>
          </p>
        </div>
      </Workspace>
    );
  }

  if (error && !run) {
    return (
      <Workspace>
        <div className="screen">
          <h1 className="screen__title">This run could not be loaded</h1>
          <p className="screen__error" role="alert">
            {error.message}
          </p>
          <p>
            <Link to="/">Start a new run from an idea</Link>
          </p>
        </div>
      </Workspace>
    );
  }

  if (!run) {
    return (
      <Workspace rail={<RailMessage>Loading the tally…</RailMessage>}>
        <div className="screen">
          <p role="status">Loading run…</p>
        </div>
      </Workspace>
    );
  }

  // Links to a failed run open Drafts; one that failed while planning has none to show.
  if (planFailed(run) && here !== "plan") {
    return <Navigate to={`/runs/${encodeURIComponent(run.id)}/plan`} replace />;
  }

  // No tally means no plan was made, so nothing could be bought.
  const rail = run.tally ? (
    <TallySummary tally={run.tally} budget={run.budget} monthlyCredits={monthlyCredits} />
  ) : (
    <RailMessage>0 credits spent</RailMessage>
  );

  // Each screen's headline and primary say where you are and what to do. Two things are
  // left to say here: status changes for screen readers, and a way to where the work is
  // when you look at another step (or the run has ended).
  const { now, next } = nowNext(run, here);
  // The finished video's own line says spent and saved; a second credits line would repeat it.
  const finished = here === "final" && run.status === "FINAL_READY" && run.video_url !== null;

  return (
    <>
      <p className="visually-hidden" role="status" aria-live="polite">
        {now}
      </p>
      <Workspace rail={finished ? undefined : rail}>
        {next.kind === "go" && (
          <p className="elsewhere">
            <Link
              className="button button--primary elsewhere__go"
              to={next.to === "new" ? "/" : `/runs/${encodeURIComponent(run.id)}/${next.to}`}
            >
              {next.label}
            </Link>
          </p>
        )}
        {error && (
          <div className="lost-contact">
            <p className="screen__error" role="alert">
              Lost contact with the server: {error.message}
            </p>
            <button type="button" className="lost-contact__retry" onClick={() => void refresh()}>
              Try again
            </button>
          </div>
        )}
        <Outlet context={{ run, refresh, monthlyCredits, setMonthlyCredits } satisfies RunContext} />
      </Workspace>
    </>
  );
}
