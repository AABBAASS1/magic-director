import type { ReactNode } from "react";
import { Link, Outlet, useOutletContext, useParams } from "react-router-dom";
import { BudgetMeter, TallyPanel } from "../components/TallyPanel";
import { useMonthlyCredits } from "../hooks/useMonthlyCredits";
import { useRun } from "../hooks/useRun";
import { type RunContext, STATUS_LABELS } from "./runContext";
import type { ShellContext } from "./Shell";
import "./Layouts.css";

/** Two columns: the step's work on the left, the tally rail on the right. */
function Workspace({
  rail,
  mainFirst = false,
  children,
}: {
  rail?: ReactNode;
  /** Narrow screens show the work before the tally (Idea: nothing to tally yet). */
  mainFirst?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={mainFirst ? "workspace workspace--main-first" : "workspace"}>
      {/* The skip link's target; tabIndex lets it take focus without being a tab stop. */}
      <main className="workspace__main" id="work" tabIndex={-1}>
        {children}
      </main>
      {rail && (
        <aside className="workspace__rail" aria-label="Credits tally">
          {rail}
        </aside>
      )}
    </div>
  );
}

function RailMessage({ children }: { children: ReactNode }) {
  return <div className="rail-message">{children}</div>;
}

/** No run yet, so nothing is predicted or spent: the meter is all headroom. */
const NO_RUN = { spent: 0, reserved: 0, forecast_left: 0 };

export function IdeaLayout() {
  // Undefined when rendered outside the Shell (tests); then the meter is simply left out.
  const health = useOutletContext<ShellContext | undefined>()?.health;

  return (
    <Workspace
      mainFirst
      rail={
        <RailMessage>
          <h2 className="rail-message__title">Tally</h2>
          {typeof health?.default_budget === "number" && (
            <BudgetMeter tally={NO_RUN} budget={health.default_budget} />
          )}
          <p>
            No run yet. A new run starts with this budget as its hard cap; once your idea is
            planned, its forecast fills the meter.
          </p>
        </RailMessage>
      }
    >
      <Outlet />
    </Workspace>
  );
}

/** Loads the run named in the URL once and shares it with every step screen. */
export function RunLayout() {
  const { id = "" } = useParams();
  const { run, error, refresh } = useRun(id);
  const [monthlyCredits, setMonthlyCredits] = useMonthlyCredits();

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
    <Workspace rail={rail}>
      {/* Screen readers hear each status change (render progress); screens show it visibly. */}
      <p className="visually-hidden" aria-live="polite">
        {STATUS_LABELS[run.status]}
      </p>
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
  );
}
