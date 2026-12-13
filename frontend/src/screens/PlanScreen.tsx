import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, approveRun, updatePlan } from "../api/client";
import type {
  FinalResolution,
  Forecast,
  PlanSettings,
  RunOut,
  ShotForecast,
  ShotOut,
} from "../api/types";
import { STATUS_LABELS, useRunContext } from "../layout/runContext";
import { formatCredits, formatRate } from "../lib/format";
import "./PlanScreen.css";

const RESOLUTIONS: FinalResolution[] = ["480p", "720p", "1080p"];

const OFFLINE = "Could not reach the server. Check that the backend is running, then try again.";

function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : OFFLINE;
}

/** "Input should be ..." becomes "Input should be ...." only when it lacks an end stop. */
function sentence(text: string): string {
  return /[.!?]$/.test(text) ? text : `${text}.`;
}

/**
 * Step 2: the plan and what it will cost, before anything is spent.
 *
 * Every number and every draft decision here comes from the backend's forecast, shown
 * verbatim. The one rule this screen adds is a display gate: when the forecast is over
 * the budget, Approve waits for an explicit tick. The backend's spend gate still stops
 * every render at the cap, ticked or not.
 */
export function PlanScreen() {
  const { run } = useRunContext();

  if (run.status === "COMING_SOON") {
    return (
      <div className="screen">
        <h1 className="screen__title">No plan for this idea</h1>
        <p>
          Imagine Engine makes Shorts for now, so this idea was not planned.{" "}
          <Link to="/">Go back to the Idea step</Link> to plan a Short instead.
        </p>
      </div>
    );
  }

  if (!run.forecast) {
    return (
      <div className="screen">
        <h1 className="screen__title">Plan and cost</h1>
        <p>
          This run has no forecast, so nothing can be approved or spent.{" "}
          <Link to="/">Start a new run from an idea</Link>.
        </p>
      </div>
    );
  }

  return <PlanDetails run={run} forecast={run.forecast} />;
}

function PlanDetails({ run, forecast }: { run: RunOut; forecast: Forecast }) {
  const editable = run.status === "PLANNED";

  return (
    <div className="screen screen--wide plan">
      <header className="plan__header">
        <h1 className="screen__title">Plan and cost</h1>
        <p className="screen__lead plan__idea">{run.idea}</p>
        {!editable && (
          <p className="plan__locked">
            {STATUS_LABELS[run.status]}. This plan was approved, so its settings are locked.{" "}
            <Link to={`/runs/${run.id}/drafts`}>Go to Drafts</Link>
          </p>
        )}
      </header>

      <ShotsTable shots={run.shots} forecast={forecast} />
      <CostSection run={run} forecast={forecast} editable={editable} />
    </div>
  );
}

// ---- shots --------------------------------------------------------------------------

function ShotsTable({ shots, forecast }: { shots: ShotOut[]; forecast: Forecast }) {
  const costs = new Map<number, ShotForecast>(forecast.shots.map((shot) => [shot.index, shot]));

  return (
    <section className="plan__section" aria-labelledby="plan-shots-title">
      <h2 id="plan-shots-title" className="plan__title">
        Shots
      </h2>
      <table className="shots">
        <thead>
          <tr>
            <th scope="col" className="shots__index">
              #
            </th>
            <th scope="col">Shot</th>
            <th scope="col">Model</th>
            <th scope="col" className="shots__figure">
              Length
            </th>
            <th scope="col" className="shots__figure">
              Draft
            </th>
            <th scope="col" className="shots__figure">
              Full quality
            </th>
            <th scope="col">Draft decision</th>
          </tr>
        </thead>
        <tbody>
          {shots.map((shot) => {
            const cost = costs.get(shot.index);
            const policy = cost?.policy ?? shot.policy;
            return (
              <tr key={shot.id}>
                <th scope="row" className="shots__index">
                  <span className="visually-hidden">Shot</span> {shot.index + 1}
                </th>
                <td data-label="Shot">
                  <p className="shots__description">{shot.description}</p>
                  <p className="shots__prompt">{shot.prompt}</p>
                </td>
                <td data-label="Model">
                  <span className="shots__model">{shot.model}</span>
                </td>
                <td data-label="Length" className="shots__figure">
                  <span className="num">{shot.seconds} s</span>
                </td>
                <td data-label="Draft" className="shots__figure">
                  {cost && cost.draft > 0 ? (
                    <span className="num">{formatCredits(cost.draft)}</span>
                  ) : (
                    <span className="shots__none">skipped</span>
                  )}
                </td>
                <td data-label="Full quality" className="shots__figure">
                  {cost ? <span className="num">{formatCredits(cost.final)}</span> : null}
                </td>
                <td data-label="Draft decision">
                  <p className="decision">
                    <span
                      className={`swatch swatch--${policy === "draft" ? "drafts" : "full-quality"}`}
                    />
                    {policy === "draft" ? "Draft first" : "Full quality, draft skipped"}
                  </p>
                  <p className="shots__reason">{cost?.reason ?? shot.policy_reason}</p>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

// ---- cost: settings, forecast, approval ---------------------------------------------

function CostSection({
  run,
  forecast,
  editable,
}: {
  run: RunOut;
  forecast: Forecast;
  editable: boolean;
}) {
  const { refresh, monthlyCredits, setMonthlyCredits } = useRunContext();
  const navigate = useNavigate();

  // null = show the run's value; a value = the user's edit, not yet confirmed by the server.
  const [resolutionChoice, setResolutionChoice] = useState<string | null>(null);
  const [budgetText, setBudgetText] = useState<string | null>(null);
  const [monthlyText, setMonthlyText] = useState(monthlyCredits?.toString() ?? "");
  const [saving, setSaving] = useState(false);
  const [budgetError, setBudgetError] = useState<string | null>(null);
  const [resolutionError, setResolutionError] = useState<string | null>(null);
  const [consent, setConsent] = useState(false);
  const [approving, setApproving] = useState(false);
  const [approveError, setApproveError] = useState<string | null>(null);

  const overBudget = forecast.total > run.budget;
  const canApprove = editable && !saving && !approving && (!overBudget || consent);

  /** Send one setting; the screen shows the re-forecast once the run is read again. */
  async function save(settings: PlanSettings): Promise<string | null> {
    setSaving(true);
    try {
      await updatePlan(run.id, settings);
      await refresh();
      return null;
    } catch (caught) {
      return errorText(caught);
    } finally {
      setSaving(false);
    }
  }

  async function changeResolution(value: string) {
    setResolutionChoice(value);
    setResolutionError(null);
    const failed = await save({ final_resolution: value as FinalResolution });
    if (failed) setResolutionError(`Resolution not changed. ${sentence(failed)}`);
    setResolutionChoice(null);
  }

  async function commitBudget() {
    if (budgetText === null || budgetText === String(run.budget)) {
      setBudgetText(null);
      setBudgetError(null);
      return;
    }
    const budget = Number(budgetText);
    if (budgetText.trim() === "" || Number.isNaN(budget)) {
      setBudgetError(
        `Enter the budget as a whole number of credits. It stays at ${formatCredits(run.budget)}.`,
      );
      return;
    }
    // Any number goes to the server, which decides what is valid (0, negatives, decimals
    // and budgets below what is already committed are refused with a 422 detail).
    const failed = await save({ budget });
    if (failed) {
      setBudgetError(
        `Not saved: ${sentence(failed)} The budget stays at ${formatCredits(run.budget)}.`,
      );
      return;
    }
    setBudgetError(null);
    setBudgetText(null);
  }

  function changeMonthly(text: string) {
    setMonthlyText(text);
    const credits = Number(text);
    if (text.trim() === "") setMonthlyCredits(undefined);
    else if (Number.isInteger(credits) && credits > 0) setMonthlyCredits(credits);
  }

  async function approve(event: FormEvent) {
    event.preventDefault();
    if (!canApprove) return;
    setApproving(true);
    setApproveError(null);
    try {
      await approveRun(run.id);
      await refresh();
      navigate(`/runs/${run.id}/drafts`);
    } catch (caught) {
      setApproveError(`The plan was not approved. ${sentence(errorText(caught))}`);
      setApproving(false);
    }
  }

  const budgetDescribedBy = budgetError ? "budget-hint budget-error" : "budget-hint";

  return (
    <section className="plan__section" aria-labelledby="plan-cost-title">
      <h2 id="plan-cost-title" className="plan__title">
        Cost
      </h2>

      <div className="plan__fields">
        <div className="field">
          <label className="field__label" htmlFor="plan-resolution">
            Final resolution
          </label>
          <select
            id="plan-resolution"
            className="select"
            value={resolutionChoice ?? run.final_resolution}
            disabled={!editable || saving}
            aria-describedby={resolutionError ? "resolution-error" : undefined}
            onChange={(event) => void changeResolution(event.target.value)}
          >
            {RESOLUTIONS.map((resolution) => (
              <option key={resolution} value={resolution}>
                {resolution}
              </option>
            ))}
          </select>
          {resolutionError && (
            <p className="field__error" id="resolution-error" role="alert">
              {resolutionError}
            </p>
          )}
        </div>

        <div className="field">
          <label className="field__label" htmlFor="plan-budget">
            Budget
          </label>
          <input
            id="plan-budget"
            className="input"
            type="number"
            inputMode="numeric"
            min={1}
            step={1}
            value={budgetText ?? String(run.budget)}
            disabled={!editable || saving}
            aria-invalid={budgetError ? true : undefined}
            aria-describedby={budgetDescribedBy}
            onChange={(event) => setBudgetText(event.target.value)}
            onBlur={() => void commitBudget()}
            onKeyDown={(event) => {
              if (event.key === "Enter") event.currentTarget.blur();
            }}
          />
          <p className="field__hint" id="budget-hint">
            Credits. The hard cap: spending stops here.
          </p>
          {budgetError && (
            <p className="field__error" id="budget-error" role="alert">
              {budgetError}
            </p>
          )}
        </div>

        <div className="field">
          <label className="field__label" htmlFor="plan-monthly">
            Monthly credits
          </label>
          <input
            id="plan-monthly"
            className="input"
            type="number"
            inputMode="numeric"
            min={1}
            step={1}
            value={monthlyText}
            aria-describedby="monthly-hint"
            onChange={(event) => changeMonthly(event.target.value)}
          />
          <p className="field__hint" id="monthly-hint">
            Optional. The tally shows the budget as a share of it. Kept in this browser.
          </p>
        </div>
      </div>

      <ForecastTable forecast={forecast} budget={run.budget} />

      <p className="plan__hint">
        Remaining in the tally is the budget minus spent and reserved credits. Headroom on the meter
        also subtracts the forecast.
      </p>

      {editable && (
        <form className="plan__approve" onSubmit={approve}>
          {overBudget && (
            <div className="plan__over">
              <p>
                The forecast (<span className="num">{formatCredits(forecast.total)}</span>) is over
                the budget (<span className="num">{formatCredits(run.budget)}</span>). Raise the
                budget, pick a lower resolution, or approve anyway: rendering pauses at the cap and
                asks before spending more.
              </p>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(event) => setConsent(event.target.checked)}
                />
                Approve anyway, the cap still applies
              </label>
            </div>
          )}
          <div className="plan__approve-row">
            <button
              type="submit"
              className="button button--primary"
              disabled={!canApprove}
              aria-busy={approving}
            >
              {approving ? "Approving…" : "Approve and start rendering"}
            </button>
            <p className="field__hint">
              Spending never goes past the budget of{" "}
              <span className="num">{formatCredits(run.budget)}</span> credits.
            </p>
          </div>
          {approveError && (
            <p className="screen__error" role="alert">
              {approveError}
            </p>
          )}
        </form>
      )}
    </section>
  );
}

/** The forecast's own breakdown: drafts, expected re-rolls (with their rate), finals, total. */
function ForecastTable({ forecast, budget }: { forecast: Forecast; budget: number }) {
  return (
    <table className="breakdown">
      <caption className="breakdown__caption">Forecast at {forecast.final_resolution}</caption>
      <tbody>
        <tr>
          <th scope="row">
            <span className="swatch swatch--drafts" />
            Drafts
          </th>
          <td className="num">{formatCredits(forecast.drafts)}</td>
        </tr>
        <tr>
          <th scope="row">
            <span className="swatch swatch--reroll" />
            Expected re-rolls at rate {formatRate(forecast.reroll_rate)}{" "}
            <span className="breakdown__source">({forecast.reroll_source})</span>
          </th>
          <td className="num">{formatCredits(forecast.rerolls)}</td>
        </tr>
        <tr>
          <th scope="row">
            <span className="swatch swatch--full-quality" />
            Full quality
          </th>
          <td className="num">{formatCredits(forecast.finals)}</td>
        </tr>
        <tr className="breakdown__total">
          <th scope="row">Total</th>
          <td className="num">{formatCredits(forecast.total)}</td>
        </tr>
        <tr
          className={
            forecast.total > budget
              ? "breakdown__budget breakdown__budget--over"
              : "breakdown__budget"
          }
        >
          <th scope="row">Budget</th>
          <td className="num">{formatCredits(budget)}</td>
        </tr>
      </tbody>
    </table>
  );
}
