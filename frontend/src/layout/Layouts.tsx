import { type ReactNode, useEffect } from "react";
import { Link, Outlet, useMatch, useOutletContext, useParams } from "react-router-dom";
import { TallyPanel } from "../components/TallyPanel";
import { useMonthlyCredits } from "../hooks/useMonthlyCredits";
import { useRun } from "../hooks/useRun";
import { stageOf } from "../lib/stage";
import { STEPS, type StepSlug } from "../steps";
import { NowNextBar } from "./NowNextBar";
import type { RunContext } from "./runContext";
import type { ShellContext } from "./Shell";
import "./Layouts.css";

/**
 * Two columns: the step's work on the left, the tally rail on the right. Narrow screens
 * stack them with the work first, so each step's one primary action is in the first view.
 */
function Workspace({ rail, children }: { rail?: ReactNode; children: ReactNode }) {
  return (
    <div className={rail ? "workspace" : "workspace workspace--solo"}>
      {/* The skip link's target; tabIndex lets it take focus without being a tab stop. */}
      <main className="workspace__main" id="work" tabIndex={-1}>
        {children}
      </main>
      {rail && (
        <aside className="workspace__rail card rise" aria-label="Credits tally">
          {rail}
        </aside>
      )}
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
  useEffect(() => {
    setRunStage?.(
      status && stage
        ? { status, stage, working: status === "DRAFTING" || status === "FINALIZING" }
        : null,
    );
    return () => setRunStage?.(null);
  }, [setRunStage, status, stage]);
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

  const rail = run.tally ? (
    <TallyPanel tally={run.tally} budget={run.budget} monthlyCredits={monthlyCredits} />
  ) : (
    <RailMessage>
      <h2 className="rail-message__title">Tally</h2>
      <p>This run has no forecast, so nothing will be spent.</p>
    </RailMessage>
  );

  return (
    <>
      {/* Where the run is and what you do next; its "now" line is a polite live region,
          so screen readers hear each status change and render count. */}
      <div className="nownext-wrap">
        <NowNextBar run={run} here={here} />
      </div>
      <Workspace rail={rail}>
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
