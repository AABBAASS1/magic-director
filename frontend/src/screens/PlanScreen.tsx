import { type FormEvent, useEffect, useRef, useState } from "react";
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

const WHOLE_NUMBER = "Enter the budget as a whole number of credits.";

/**
 * Plain words for the two budget mistakes people make most (a fraction, or 0 and below),
 * matched on the validator's wording. Any other refusal (for example a budget below the
 * credits already committed) is shown as the server said it.
 */
function budgetErrorText(caught: unknown): string {
  if (caught instanceof ApiError && caught.status === 422) {
    if (/valid integer/i.test(caught.message)) return WHOLE_NUMBER;
    if (/greater than or equal to 1/i.test(caught.message)) {
      return "The budget must be at least 1 credit.";
    }
  }
  return `Not saved: ${sentence(errorText(caught))}`;
}

/** "1 shot renders" / "2 shots render": the verb agrees with the count. */
function shots(count: number, singular: string, plural: string): string {
  return count === 1 ? `1 shot ${singular}` : `${count} shots ${plural}`;
}

/**
 * What pressing Approve starts, counted from the backend's per-shot draft policy:
 * drafted shots render a cheap draft to review, the others render at full quality.
 */
function startsNow(forecast: Forecast): string {
  const drafted = forecast.shots.filter((shot) => shot.policy === "draft").length;
  const direct = forecast.shots.length - drafted;
  const parts = [];
  if (drafted > 0) parts.push(shots(drafted, "renders a draft", "render drafts") + " for review");
  if (direct > 0) parts.push(shots(direct, "renders", "render") + " at full quality directly");
  return `Starts now: ${parts.join(", ")}.`;
}

/** How long "Total 1,872 → 576" stays on screen after a setting is re-priced. */
const REPRICED_MS = 5000;

/** The re-pricing note beside the total: busy, or the total before and after. */
type Pricing = { kind: "saving" } | { kind: "repriced"; before: number; after: number } | null;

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
  const { refresh } = useRunContext();
  const editable = run.status === "PLANNED";
  const [pricing, setPricing] = useState<Pricing>(null);
  const saving = pricing?.kind === "saving";

  // The before -> after note fades out on its own; a newer save replaces it.
  useEffect(() => {
    if (pricing?.kind !== "repriced") return;
    const timer = window.setTimeout(() => setPricing(null), REPRICED_MS);
    return () => window.clearTimeout(timer);
  }, [pricing]);

  /**
   * Send one setting, then read the run again so the whole screen shows the new
   * forecast. Returns the error to show, or null when it was saved.
   */
  async function save(settings: PlanSettings, describeError = errorText): Promise<string | null> {
    const before = forecast.total;
    setPricing({ kind: "saving" });
    try {
      const updated = await updatePlan(run.id, settings);
      await refresh();
      const after = updated.forecast?.total;
      // A budget change leaves the total alone; "1,872 → 1,872" would only be noise.
      setPricing(
        after === undefined || after === before ? null : { kind: "repriced", before, after },
      );
      return null;
    } catch (caught) {
      setPricing(null);
      return describeError(caught);
    }
  }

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

      <DecisionBar
        run={run}
        forecast={forecast}
        editable={editable}
        saving={saving}
        pricing={pricing}
      />
      <ShotsTable shots={run.shots} forecast={forecast} />
      <CostSection run={run} forecast={forecast} editable={editable} saving={saving} save={save} />
    </div>
  );
}

// ---- the decision: total against budget, and Approve --------------------------------

function DecisionBar({
  run,
  forecast,
  editable,
  saving,
  pricing,
}: {
  run: RunOut;
  forecast: Forecast;
  editable: boolean;
  saving: boolean;
  pricing: Pricing;
}) {
  const { refresh } = useRunContext();
  const navigate = useNavigate();
  // The tick is consent to THIS forecast against THIS budget. If either changes, the
  // key changes and the box is unticked again, so an old consent never carries over.
  const consentKey = `${run.budget}/${forecast.total}`;
  const [consentFor, setConsentFor] = useState<string | null>(null);
  const consent = consentFor === consentKey;
  const [approving, setApproving] = useState(false);
  const [approveError, setApproveError] = useState<string | null>(null);
  // State updates land on the next render; the ref blocks a second press before that.
  const approveSent = useRef(false);

  const overBudget = forecast.total > run.budget;
  const canApprove = editable && !saving && !approving && (!overBudget || consent);

  async function approve(event: FormEvent) {
    event.preventDefault();
    if (!canApprove || approveSent.current) return;
    approveSent.current = true;
    setApproving(true);
    setApproveError(null);
    try {
      await approveRun(run.id);
      await refresh();
      navigate(`/runs/${run.id}/drafts`);
    } catch (caught) {
      setApproveError(`The plan was not approved. ${sentence(errorText(caught))}`);
      setApproving(false);
      approveSent.current = false;
    }
  }

  let pricingText = "";
  if (pricing?.kind === "saving") pricingText = "Re-pricing…";
  if (pricing?.kind === "repriced") {
    pricingText = `Total ${formatCredits(pricing.before)} → ${formatCredits(pricing.after)}`;
  }

  return (
    <section className="verdict" aria-label="Decision">
      <div className="verdict__summary">
        <dl className="verdict__figures">
          <div className="verdict__figure">
            <dt>Total</dt>
            <dd>
              <span className="num verdict__total">{formatCredits(forecast.total)}</span>
              {overBudget && <span className="verdict__over">Over budget</span>}
            </dd>
          </div>
          <div className="verdict__figure">
            <dt>Budget</dt>
            <dd>
              <span className="num">{formatCredits(run.budget)}</span>
            </dd>
          </div>
        </dl>
        {/* Always in the page, so screen readers hear each change to it. */}
        <p className="verdict__pricing" aria-live="polite">
          {pricingText}
        </p>
      </div>

      {editable && (
        <form className="verdict__form" onSubmit={approve}>
          <div id="over-budget" aria-live="polite">
            {overBudget && (
              <div className="plan__over">
                <p>
                  The forecast (<span className="num">{formatCredits(forecast.total)}</span>) is
                  over the budget (<span className="num">{formatCredits(run.budget)}</span>).{" "}
                  <a href="#plan-budget">Raise the budget</a>, pick a lower resolution, or approve
                  anyway: rendering pauses at the cap and asks before spending more.
                </p>
                <label className="checkbox">
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(event) => setConsentFor(event.target.checked ? consentKey : null)}
                  />
                  Approve anyway, the cap still applies
                </label>
              </div>
            )}
          </div>
          <div className="verdict__approve">
            <button
              type="submit"
              className="button button--primary"
              disabled={!canApprove}
              aria-busy={approving}
              aria-describedby={overBudget ? "over-budget approve-starts" : "approve-starts"}
            >
              {approving
                ? "Approving…"
                : `Approve ${formatCredits(forecast.total)} credits and start rendering`}
            </button>
            <p className="field__hint" id="approve-starts">
              <span>{startsNow(forecast)}</span> Spending never goes past the budget.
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

// ---- shots --------------------------------------------------------------------------

/** A cost cell with no figure: a dash on screen, words for screen readers. */
function NoCost({ label }: { label: string }) {
  return (
    <span className="shots__none">
      <span aria-hidden="true">—</span>
      <span className="visually-hidden">{label}</span>
    </span>
  );
}

function ShotsTable({ shots, forecast }: { shots: ShotOut[]; forecast: Forecast }) {
  const costs = new Map<number, ShotForecast>(forecast.shots.map((shot) => [shot.index, shot]));
  const totalSeconds = shots.reduce((sum, shot) => sum + shot.seconds, 0);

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
                <td data-label="Draft" className="shots__figure" data-testid="draft-cost">
                  {cost && cost.draft > 0 ? (
                    <span className="num">{formatCredits(cost.draft)}</span>
                  ) : (
                    <NoCost label="no draft" />
                  )}
                </td>
                <td data-label="Full quality" className="shots__figure" data-testid="full-cost">
                  {cost ? (
                    <span className="num">{formatCredits(cost.final)}</span>
                  ) : (
                    <NoCost label="not priced" />
                  )}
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
        <tfoot>
          <tr className="shots__total">
            <th scope="row" colSpan={3}>
              Total length
            </th>
            <td className="shots__figure">
              <span className="num">{totalSeconds} s</span>
            </td>
            <td colSpan={3} />
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

// ---- cost: settings and the forecast breakdown --------------------------------------

function CostSection({
  run,
  forecast,
  editable,
  saving,
  save,
}: {
  run: RunOut;
  forecast: Forecast;
  editable: boolean;
  saving: boolean;
  save: (settings: PlanSettings, describeError?: (caught: unknown) => string) => Promise<string | null>;
}) {
  const { monthlyCredits, setMonthlyCredits } = useRunContext();

  // null = show the run's value; a value = the user's edit, not yet confirmed by the server.
  const [resolutionChoice, setResolutionChoice] = useState<string | null>(null);
  const [budgetText, setBudgetText] = useState<string | null>(null);
  const [monthlyText, setMonthlyText] = useState(monthlyCredits?.toString() ?? "");
  const [budgetError, setBudgetError] = useState<string | null>(null);
  const [resolutionError, setResolutionError] = useState<string | null>(null);
  const [monthlyError, setMonthlyError] = useState(false);

  async function changeResolution(value: string) {
    setResolutionChoice(value);
    setResolutionError(null);
    const failed = await save({ final_resolution: value as FinalResolution });
    if (failed) setResolutionError(`Resolution not changed. ${sentence(failed)}`);
    setResolutionChoice(null);
  }

  const keeps = `It stays at ${formatCredits(run.budget)}.`;

  async function commitBudget() {
    if (budgetText === null || budgetText === String(run.budget)) {
      resetBudget();
      return;
    }
    const budget = Number(budgetText);
    if (budgetText.trim() === "" || Number.isNaN(budget)) {
      setBudgetError(`${WHOLE_NUMBER} ${keeps}`);
      return;
    }
    // Any number goes to the server, which decides what is valid (0, negatives, decimals
    // and budgets below what is already committed are refused with a 422 detail).
    const failed = await save({ budget }, budgetErrorText);
    if (failed) {
      setBudgetError(`${failed} ${keeps}`);
      return;
    }
    resetBudget();
  }

  /** Back to the saved budget: the field shows it again and the error goes. */
  function resetBudget() {
    setBudgetText(null);
    setBudgetError(null);
  }

  function changeMonthly(text: string) {
    setMonthlyText(text);
    const credits = Number(text);
    if (text.trim() === "") {
      setMonthlyError(false);
      setMonthlyCredits(undefined);
    } else if (Number.isInteger(credits) && credits > 0) {
      setMonthlyError(false);
      setMonthlyCredits(credits);
    } else {
      setMonthlyError(true);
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
            <div className="field__error-row">
              <p className="field__error" id="budget-error" role="alert">
                {budgetError}
              </p>
              <button type="button" className="button button--small" onClick={resetBudget}>
                Reset to {formatCredits(run.budget)}
              </button>
            </div>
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
            aria-invalid={monthlyError ? true : undefined}
            aria-describedby={monthlyError ? "monthly-hint monthly-error" : "monthly-hint"}
            onChange={(event) => changeMonthly(event.target.value)}
          />
          <p className="field__hint" id="monthly-hint">
            Optional. The tally shows the budget as a share of it. Kept in this browser.
          </p>
          {monthlyError && (
            <p className="field__error" id="monthly-error">
              Enter a whole number of credits above 0, or leave it empty. Nothing was stored.
            </p>
          )}
        </div>
      </div>

      <ForecastTable forecast={forecast} />
    </section>
  );
}

/** The forecast's own breakdown: drafts, expected re-rolls (with their rate), finals, total. */
function ForecastTable({ forecast }: { forecast: Forecast }) {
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
            <span className="breakdown__definition">
              A re-roll is a draft rendered again because it missed; the rate is how often
              that is expected.
            </span>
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
      </tbody>
    </table>
  );
}
