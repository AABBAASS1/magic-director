import type { ReactNode } from "react";
import { Link, Outlet, useParams } from "react-router-dom";
import { TallyPanel } from "../components/TallyPanel";
import { useMonthlyCredits } from "../hooks/useMonthlyCredits";
import { useRun } from "../hooks/useRun";
import { type RunContext, STATUS_LABELS } from "./runContext";
import "./Layouts.css";

/** Two columns: the step's work on the left, the tally rail on the right. */
function Workspace({ rail, children }: { rail?: ReactNode; children: ReactNode }) {
  return (
    <div className="workspace">
      <main className="workspace__main">{children}</main>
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

export function IdeaLayout() {
  return (
    <Workspace
      rail={
        <RailMessage>
          <h2 className="rail-message__title">Tally</h2>
          <p>No run yet. Once your idea is planned, its forecast appears here against the cap.</p>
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
