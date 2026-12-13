import type { CSSProperties } from "react";
import type { SavingsSource, Tally } from "../api/types";
import { formatCredits, formatRate } from "../lib/format";
import { meterDescription, meterSegments, shareOfBudget } from "./budgetMeter";
import "./TallyPanel.css";

export interface TallyPanelProps {
  tally: Tally;
  budget: number;
  /** The account's monthly credits, when known, to show what share one run may use. */
  monthlyCredits?: number;
}

/** The user-facing name of each savings source (spec F5 "Savings by source"). */
const SOURCE_NAMES: Record<SavingsSource, string> = {
  drafts_caught: "Drafts caught",
  prompt_check: "Prompt check",
  model_choice: "Model choice",
  dropped_shots: "Dropped shots",
};

/**
 * The credits tally shown beside every step: where the budget stands, what the run is
 * predicted to cost, what it has spent, what it saved and how each figure was worked out.
 * Formulas come from the backend and are shown verbatim so anyone can redo the sums.
 */
export function TallyPanel({ tally, budget, monthlyCredits }: TallyPanelProps) {
  const showMonthlyShare = monthlyCredits !== undefined && monthlyCredits > 0;

  return (
    <section className="tally" aria-labelledby="tally-heading">
      <header className="tally__header">
        <h2 id="tally-heading" className="tally__title">
          Tally
        </h2>
        <span className="tally__basis">{tally.basis}</span>
      </header>

      <BudgetMeter tally={tally} budget={budget} />

      {tally.overrun > 0 && (
        <p className="tally__overrun" role="alert">
          The provider charged {formatCredits(tally.overrun)} credits more than quoted.
          Spending on this run is frozen to protect your budget. Start a new run to keep going.
        </p>
      )}

      <table className="tally__figures">
        <tbody>
          <FigureRow label="Predicted" credits={tally.predicted} />
          <FigureRow label="Spent" credits={tally.spent} />
          <FigureRow label="Saved" credits={tally.saved} />
          <FigureRow label="Remaining" credits={tally.remaining} />
        </tbody>
      </table>

      <p className="tally__budget">
        Budget <span className="tally__number">{formatCredits(budget)}</span>
        {showMonthlyShare && (
          <>
            {" "}
            = {Math.round((budget / monthlyCredits) * 100)}% of{" "}
            <span className="tally__number">{formatCredits(monthlyCredits)}</span> monthly
            credits
          </>
        )}
      </p>

      <section className="tally__group" aria-labelledby="tally-savings-heading">
        <h3 id="tally-savings-heading" className="tally__subtitle">
          Savings by source
        </h3>
        {tally.savings.length === 0 ? (
          <p className="tally__empty">No savings lines for this run.</p>
        ) : (
          <ul className="tally__lines">
            {tally.savings.map((line) => (
              <li key={line.source} className="tally__line">
                <div className="tally__line-head">
                  <span className="tally__line-name">{SOURCE_NAMES[line.source]}</span>
                  <span className="tally__line-basis">{line.basis}</span>
                  <span className="tally__number tally__line-credits">
                    {formatCredits(line.credits)}
                  </span>
                </div>
                <p className="tally__formula">{line.formula}</p>
                {line.note && <p className="tally__note">{line.note}</p>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="tally__group" aria-labelledby="tally-baseline-heading">
        <h3 id="tally-baseline-heading" className="tally__subtitle">
          Baseline
        </h3>
        <p className="tally__hint">Full quality every time, re-rolls included.</p>
        <p className="tally__formula">{tally.baseline_formula}</p>
      </section>

      <table className="tally__figures tally__figures--quiet">
        <tbody>
          <tr>
            <th scope="row">Re-roll rate</th>
            <td>
              <span className="tally__number">{formatRate(tally.reroll_rate)}</span>{" "}
              <span className="tally__source">{tally.reroll_source}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  );
}

function FigureRow({ label, credits }: { label: string; credits: number }) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td className="tally__number">{formatCredits(credits)}</td>
    </tr>
  );
}

/**
 * The signature strip. Its full width is the budget; segments run spent (ink), reserved
 * (yellow), forecast still to spend (grey), headroom (white). A red edge marks the hard
 * cap, and a forecast past the cap spills over that edge in red.
 */
function BudgetMeter({ tally, budget }: { tally: Tally; budget: number }) {
  const segments = meterSegments(tally, budget);
  // Real spend past the cap is only drawn up to the cap; say so instead of a smaller "Spent".
  const spentPastCap = tally.spent > segments.spent;
  // With no budget at all, everything is over the cap: draw the full spill.
  const overflowStyle = {
    "--over-share": budget > 0 ? `${(segments.overCap / budget) * 100}%` : "100%",
  } as CSSProperties;

  return (
    <figure className="meter">
      <div className="meter__frame">
        <div className="meter__track" role="img" aria-label={meterDescription(segments, budget, spentPastCap)}>
          <span
            className="meter__segment meter__segment--spent"
            style={{ width: shareOfBudget(segments.spent, budget) }}
          />
          <span
            className="meter__segment meter__segment--reserved"
            style={{ width: shareOfBudget(segments.reserved, budget) }}
          />
          <span
            className="meter__segment meter__segment--forecast"
            style={{ width: shareOfBudget(segments.forecastLeft, budget) }}
          />
          {segments.overCap > 0 && <span className="meter__overflow" style={overflowStyle} />}
          <span className="meter__cap" />
        </div>
      </div>
      <figcaption className="meter__caption" aria-hidden="true">
        <ul className="meter__legend">
          <LegendItem
            kind="spent"
            label={spentPastCap ? "Spent under cap" : "Spent"}
            credits={segments.spent}
          />
          <LegendItem kind="reserved" label="Reserved" credits={segments.reserved} />
          <LegendItem
            kind="forecast"
            label={segments.overCap > 0 ? "Forecast under cap" : "Forecast"}
            credits={segments.forecastLeft}
          />
          {segments.overCap > 0 ? (
            <LegendItem kind="over" label="Over cap" credits={segments.overCap} />
          ) : (
            <LegendItem kind="headroom" label="Headroom" credits={segments.headroom} />
          )}
        </ul>
        <span className="meter__cap-label">Cap {formatCredits(budget)}</span>
      </figcaption>
    </figure>
  );
}

function LegendItem({ kind, label, credits }: { kind: string; label: string; credits: number }) {
  return (
    <li className="meter__legend-item">
      <span className={`meter__swatch meter__swatch--${kind}`} />
      {label} <span className="tally__number">{formatCredits(credits)}</span>
    </li>
  );
}
