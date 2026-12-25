import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, approveRun, editBrief, updatePlan, uploadAnchor } from "../api/client";
import type {
  Brief,
  FinalResolution,
  Forecast,
  PlanSettings,
  RunOut,
  ShotForecast,
  ShotOut,
} from "../api/types";
import { useRunContext } from "../layout/runContext";
import { WHOLE_NUMBER, budgetErrorText, errorText, sentence } from "../lib/errors";
import { AnchorChoice } from "../components/AnchorChoice";
import { BriefChecklist } from "../components/BriefChecklist";
import { ShotCostBars } from "../components/Charts";
import { BriefNode } from "../components/BriefNode";
import { Canvas, CanvasColumn } from "../components/Canvas";
import { fanWires } from "../lib/wire";
import { firstRenderCost } from "../lib/anchor";
import { formatCredits, formatRate } from "../lib/format";
import { planFailed } from "../lib/stage";
import { IdeaScreen } from "./IdeaScreen";
import "./PlanScreen.css";

const RESOLUTIONS: FinalResolution[] = ["480p", "720p", "1080p"];

/**
 * What pressing Approve buys: only the first thing, because each later one waits for an OK of
 * its own. Photos to pick from; with the user's own photo, the shot pictures or the clips.
 */
function startsNow(forecast: Forecast, ownPhoto: boolean): string {
  const [what, cost] =
    (forecast.anchor ?? 0) > 0 && !ownPhoto
      ? [(forecast.takes ?? 1) > 1 ? `${forecast.takes} photos` : "One photo", forecast.anchor ?? 0]
      : (forecast.stills ?? 0) > 0
        ? ["Shot pictures", forecast.stills ?? 0]
        : ["Clips", firstRenderCost(forecast)];
  return `${what} first, ${formatCredits(cost)} credits`;
}

/** How long "Total changed from 1,872 to 576" stays on screen after a setting is re-priced. */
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

  if (planFailed(run)) {
    const reason = run.failure_reason ?? "The planner stopped before it made a plan.";
    // The key clears "Planning…" when trying again leads to another failed run.
    return <IdeaScreen key={run.id} failed={{ idea: run.idea, reason }} />;
  }

  if (!run.forecast) {
    return (
      <div className="screen">
        <h1 className="screen__title">No forecast</h1>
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
  const [detailsOpen, setDetailsOpen] = useState(false);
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
      // A budget change leaves the total alone; "from 1,872 to 1,872" would only be noise.
      setPricing(
        after === undefined || after === before ? null : { kind: "repriced", before, after },
      );
      return null;
    } catch (caught) {
      setPricing(null);
      return describeError(caught);
    }
  }

  /** A 409 or 502 means the run is not what this screen shows: read it again. */
  async function refreshIfRefused(caught: unknown): Promise<void> {
    if (caught instanceof ApiError && (caught.status === 409 || caught.status === 502)) {
      await refresh();
    }
  }

  /** Send the edited brief; the backend remakes the prompts and re-prices. Throws its message. */
  async function saveBrief(brief: Brief): Promise<void> {
    const before = forecast.total;
    setPricing({ kind: "saving" });
    try {
      const updated = await editBrief(run.id, brief);
      await refresh();
      const after = updated.forecast?.total;
      setPricing(
        after === undefined || after === before ? null : { kind: "repriced", before, after },
      );
    } catch (caught) {
      setPricing(null);
      await refreshIfRefused(caught);
      throw caught;
    }
  }

  /** "Raise the budget": open Details and put the cursor in the budget field. */
  function openBudget() {
    setDetailsOpen(true);
    window.setTimeout(() => {
      const field = document.getElementById("plan-budget");
      field?.scrollIntoView?.({ block: "center" });
      field?.focus();
    }, 0);
  }

  /** Use the user's own photo as the anchor (free), then read the run again. */
  async function useOwnPhoto(file: File): Promise<void> {
    try {
      await uploadAnchor(run.id, file);
    } catch (caught) {
      await refreshIfRefused(caught);
      throw new Error(errorText(caught));
    }
    await refresh();
  }

  return (
    <div className="screen plan">
      <h1 className="screen__title">Your plan</h1>
      {/* The brief says it again on screen, so the idea in full is for screen readers only. */}
      <p className="visually-hidden">{run.idea}</p>
      {!editable && <p className="visually-hidden">Approved, so the plan is locked.</p>}

      <Canvas layout="plan" wires={fanWires("brief", run.shots.length, editable ? "waiting" : undefined)}>
        <CanvasColumn>
          {run.brief && editable ? (
            <section className="node plan__brief" data-node="brief" aria-label="Brief">
              {/* A saved brief arrives as a new object: remount, so the form starts from it. */}
              <BriefChecklist
                key={JSON.stringify(run.brief)}
                brief={run.brief}
                editable
                onSave={saveBrief}
              />
              <AnchorChoice
                onUpload={useOwnPhoto}
                uploaded={run.anchor_source === "uploaded"}
                credits={run.forecast?.anchor}
              />
            </section>
          ) : (
            <BriefNode brief={run.brief} idea={run.idea} />
          )}
        </CanvasColumn>
        <CanvasColumn>
          <ShotNodes shots={run.shots} />
        </CanvasColumn>
        <CanvasColumn>
          <DecisionBar
            run={run}
            forecast={forecast}
            editable={editable}
            saving={saving}
            pricing={pricing}
            onRaiseBudget={openBudget}
          />
        </CanvasColumn>
      </Canvas>

      {/* Everything else, one level deeper: settings, the shots, the prompts and the math. */}
      <details
        className="plan__details"
        open={detailsOpen}
        onToggle={(event) => setDetailsOpen(event.currentTarget.open)}
      >
        <summary className="plan__details-summary">
          Details
          <svg className="plan__chevron" viewBox="0 0 12 12" aria-hidden="true">
            <path d="M3 4.5 6 7.5l3-3" />
          </svg>
        </summary>
        <div className="node plan__details-body">
          <CostSection run={run} editable={editable} saving={saving} save={save} />
          <ShotsTable shots={run.shots} forecast={forecast} />
          <section className="plan__math" aria-labelledby="plan-math-title">
            <h2 id="plan-math-title" className="plan__subtitle">
              The math
            </h2>
            {/* The backend's baseline: the same plan with no drafts. */}
            <p className="plan__baseline">
              Without drafts <span className="num">{formatCredits(forecast.baseline)}</span>
            </p>
            <ShotCostBars shots={forecast.shots} />
            <ForecastTable forecast={forecast} />
            <DraftReasons shots={run.shots} forecast={forecast} />
          </section>
        </div>
      </details>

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
  onRaiseBudget,
}: {
  run: RunOut;
  forecast: Forecast;
  editable: boolean;
  saving: boolean;
  pricing: Pricing;
  onRaiseBudget: () => void;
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
      await approveRun(run.id, { budget: run.budget, forecast_total: forecast.total });
      await refresh();
      navigate(`/runs/${run.id}/drafts`);
    } catch (caught) {
      setApproveError(`The plan was not approved. ${sentence(errorText(caught))}`);
      setApproving(false);
      approveSent.current = false;
      // A 409 means the plan changed under us: show the current numbers before a retry.
      if (caught instanceof ApiError && caught.status === 409) void refresh();
    }
  }

  let pricingText = "";
  if (pricing?.kind === "saving") pricingText = "Re-pricing…";
  if (pricing?.kind === "repriced") {
    pricingText = `Total changed from ${formatCredits(pricing.before)} to ${formatCredits(pricing.after)}`;
  }

  return (
    <section className="node verdict" data-node="final" aria-label="Decision">
      <p className="verdict__total">
        <span className="num verdict__figure">{formatCredits(forecast.total)}</span> credits
      </p>
      {editable && (
        <form className="verdict__form" onSubmit={approve}>
          <div id="over-budget" aria-live="polite">
            {overBudget && (
              <div className="plan__over">
                <p>
                  <span className="pill pill--red">Over budget</span>{" "}
                  <a
                    href="#plan-budget"
                    onClick={(event) => {
                      event.preventDefault();
                      onRaiseBudget();
                    }}
                  >
                    Raise the budget
                  </a>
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
              id="approve-button"
              type="submit"
              className="button button--primary"
              disabled={!canApprove}
              aria-busy={approving}
              aria-label={
                approving
                  ? undefined
                  : `Approve, ${overBudget ? `up to ${formatCredits(run.budget)}` : formatCredits(forecast.total)} credits`
              }
              aria-describedby={overBudget ? "over-budget approve-starts" : "approve-starts"}
            >
              {/* Over budget, the run stops at the cap, so that is the amount being approved. */}
              {approving
                ? "Approving…"
                : overBudget
                  ? `Approve, up to ${formatCredits(run.budget)}`
                  : "Approve"}
            </button>
            {/* What this press buys: the rest waits for an OK of its own. */}
            <p className="field__hint" id="approve-starts">
              {startsNow(forecast, run.anchor_source === "uploaded" && run.anchor_url !== null)}
            </p>
          </div>
          {approveError && (
            <p className="screen__error" role="alert">
              {approveError}
            </p>
          )}
        </form>
      )}
      {/* Always in the page, so screen readers hear each change to it. */}
      <p className="verdict__pricing" aria-live="polite">
        {pricingText}
      </p>
    </section>
  );
}

/** The shots in order, each a frame still waiting for its picture. Drafts fills the same nodes. */
function ShotNodes({ shots }: { shots: ShotOut[] }) {
  return (
    <ol className="plan__shots" aria-label="Storyboard">
      {shots.map((shot) => (
        <li key={shot.id} className="node plan__shot" data-node={`shot-${shot.index}`}>
          <span className="plan__shot-number">{shot.index + 1}</span>
          <span className="plan__shot-text">{shot.description}</span>
          <span className="num plan__shot-length">{shot.seconds} s</span>
        </li>
      ))}
    </ol>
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
      <h2 id="plan-shots-title" className="plan__subtitle">
        Shots
      </h2>
      <table className="shots">
        <thead>
          <tr>
            <th scope="col" className="shots__index">
              #
            </th>
            <th scope="col">Shot</th>
            <th scope="col" className="shots__figure">
              Length
            </th>
            <th scope="col">Cost</th>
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
                  <span className="shots__model">{shot.model}</span>
                </td>
                <td data-label="Length" className="shots__figure">
                  <span className="num">{shot.seconds} s</span>
                </td>
                <td data-label="Cost">
                  <span className="shots__costs">
                    <span className="shots__cost">
                      <span className="dot dot--drafts" aria-hidden="true" />
                      <span className="shots__cost-name">Draft</span>
                      <span className="shots__cost-value" data-testid="draft-cost">
                        {cost && cost.draft > 0 ? (
                          <span className="num">{formatCredits(cost.draft)}</span>
                        ) : (
                          <NoCost label="no draft" />
                        )}
                      </span>
                    </span>
                    <span className="shots__cost">
                      <span className="dot dot--full-quality" aria-hidden="true" />
                      <span className="shots__cost-name">Full</span>
                      <span className="shots__cost-value" data-testid="full-cost">
                        {cost ? (
                          <span className="num">{formatCredits(cost.final)}</span>
                        ) : (
                          <NoCost label="not priced" />
                        )}
                      </span>
                    </span>
                  </span>
                </td>
                <td data-label="Draft decision">
                  <span className={`pill ${policy === "draft" ? "pill--teal" : "pill--blue"}`}>
                    {policy === "draft" ? "Draft first" : "Full quality, draft skipped"}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr className="shots__total">
            <th scope="row" colSpan={2}>
              Total length
            </th>
            <td className="shots__figure">
              <span className="num">{totalSeconds} s</span>
            </td>
            <td colSpan={2} />
          </tr>
        </tfoot>
      </table>
      <h3 className="plan__subtitle plan__subtitle--small">Prompts</h3>
      <ol className="plan__prompts">
        {shots.map((shot) => (
          <li key={shot.id}>
            <span className="math__term">Shot {shot.index + 1}</span> {shot.prompt}
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Why each shot drafts first or skips the draft: the backend's reason, verbatim. */
function DraftReasons({ shots, forecast }: { shots: ShotOut[]; forecast: Forecast }) {
  const costs = new Map<number, ShotForecast>(forecast.shots.map((shot) => [shot.index, shot]));
  return (
    <section className="plan__reasons" aria-labelledby="plan-reasons-title">
      <h3 id="plan-reasons-title" className="math__term">
        Draft decisions
      </h3>
      <ul className="plan__reason-list">
        {shots.map((shot) => (
          <li key={shot.id}>
            <span className="math__term">Shot {shot.index + 1}</span>{" "}
            {costs.get(shot.index)?.reason ?? shot.policy_reason}
          </li>
        ))}
      </ul>
    </section>
  );
}

// ---- cost: settings and the forecast breakdown --------------------------------------

function CostSection({
  run,
  editable,
  saving,
  save,
}: {
  run: RunOut;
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
    const failed = await save({ budget }, (caught) => budgetErrorText(caught));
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
      <h2 id="plan-cost-title" className="plan__subtitle">
        Settings
      </h2>

      <div className="plan__fields">
        <div className="field plan__resolution">
          {/* A segmented control: three radios in one track, the choice a raised pill. */}
          <span className="field__label" id="plan-resolution-label">
            Final resolution
          </span>
          <div
            className="segmented"
            role="radiogroup"
            aria-labelledby="plan-resolution-label"
            aria-describedby={resolutionError ? "resolution-error" : undefined}
          >
            {RESOLUTIONS.map((resolution) => (
              <label key={resolution} className="segmented__option">
                <input
                  type="radio"
                  name="plan-resolution"
                  value={resolution}
                  checked={(resolutionChoice ?? run.final_resolution) === resolution}
                  disabled={!editable || saving}
                  onChange={(event) => void changeResolution(event.target.value)}
                />
                <span className="segmented__label">{resolution}</span>
              </label>
            ))}
          </div>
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
          <p className="visually-hidden" id="budget-hint">
            The hard cap, in credits.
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
            Optional.
          </p>
          {monthlyError && (
            <p className="field__error" id="monthly-error">
              Enter a whole number of credits above 0, or leave it empty. Nothing was stored.
            </p>
          )}
        </div>
      </div>

    </section>
  );
}

/**
 * The forecast's own breakdown: drafts, expected re-rolls (with their rate), finals, total.
 * Each figure carries the backend's formula verbatim, so it can be checked by hand.
 */
function ForecastTable({ forecast }: { forecast: Forecast }) {
  const pictures = (forecast.anchor ?? 0) + (forecast.stills ?? 0);
  return (
    <table className="breakdown">
      <caption className="breakdown__caption">Forecast at {forecast.final_resolution}</caption>
      <tbody>
        {pictures > 0 && (
          <tr>
            <th scope="row">
              <span className="swatch" />
              Pictures <span className="breakdown__formula">{forecast.anchor_formula}</span>{" "}
              {(forecast.stills ?? 0) > 0 && (
                <span className="breakdown__formula">{forecast.stills_formula}</span>
              )}
            </th>
            <td className="num">{formatCredits(pictures)}</td>
          </tr>
        )}
        <tr>
          <th scope="row">
            <span className="swatch swatch--drafts" />
            Drafts{" "}
            <span className="breakdown__formula">{forecast.drafts_formula}</span>
          </th>
          <td className="num">{formatCredits(forecast.drafts)}</td>
        </tr>
        <tr>
          <th scope="row">
            <span className="swatch swatch--reroll" />
            Expected re-rolls at rate {formatRate(forecast.reroll_rate)}{" "}
            <span className="breakdown__source">({forecast.reroll_source})</span>{" "}
            <span className="breakdown__definition">
              A re-roll is a shot rendered again because it missed: at draft price if it was
              drafted, at full price if not.
            </span>{" "}
            <span className="breakdown__formula">{forecast.rerolls_formula}</span>
          </th>
          <td className="num">{formatCredits(forecast.rerolls)}</td>
        </tr>
        <tr>
          <th scope="row">
            <span className="swatch swatch--full-quality" />
            Full quality{" "}
            <span className="breakdown__formula">{forecast.finals_formula}</span>
          </th>
          <td className="num">{formatCredits(forecast.finals)}</td>
        </tr>
        <tr className="breakdown__total">
          <th scope="row">
            Total{" "}
            <span className="breakdown__formula">{forecast.total_formula}</span>
          </th>
          <td className="num">{formatCredits(forecast.total)}</td>
        </tr>
      </tbody>
    </table>
  );
}
