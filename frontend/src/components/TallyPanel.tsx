import { type CSSProperties, useState } from "react";
import type { Basis, SavingsSource, Tally } from "../api/types";
import { NARROW_QUERY, useMediaQuery } from "../hooks/useMediaQuery";
import { formatCredits, formatRate } from "../lib/format";
import { type MeterFigures, meterDescription, meterSegments, shareOfBudget } from "./budgetMeter";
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
  // Narrow screens: the meter and four figures stay; the long explanations fold away.
  const narrow = useMediaQuery(NARROW_QUERY);
  const [detailsOpened, setDetailsOpened] = useState(false);
  const detailsOpen = !narrow || detailsOpened;

  return (
    <section className="tally" aria-labelledby="tally-heading">
      <header className="tally__header">
        <h2 id="tally-heading" className="tally__title">
          Tally
        </h2>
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
          {/* Each figure names its own basis: a forecast, real charges, or either. */}
          <FigureRow
            label="Predicted"
            basis={tally.closed ? "forecast at approval" : "estimate"}
            credits={tally.predicted}
          />
          {/* Ink, as in the meter legend: spent is the strip's first segment. */}
          <FigureRow label="Spent" basis="actual" credits={tally.spent} swatch="spent" />
          {/* Green is the saved hue; a zero or negative saving gets no swatch. */}
          <FigureRow
            label="Saved"
            basis={tally.basis}
            credits={tally.saved}
            swatch={tally.saved > 0 ? "saved" : undefined}
          />
          {/* One name in every state (critique F4). A closed run commits nothing new,
              but a final with an unknown outcome stays held. */}
          <FigureRow label="Left in budget" formula="budget − spent − held" credits={tally.remaining} />
        </tbody>
      </table>

      {showMonthlyShare && (
        <p className="tally__budget">
          Budget <span className="tally__number">{formatCredits(budget)}</span> ={" "}
          {Math.round((budget / monthlyCredits) * 100)}% of{" "}
          <span className="tally__number">{formatCredits(monthlyCredits)}</span> monthly credits
        </p>
      )}

      <details
        className={narrow ? "tally__more tally__more--folding" : "tally__more"}
        open={detailsOpen}
        onToggle={(event) => {
          if (narrow) setDetailsOpened(event.currentTarget.open);
        }}
      >
        <summary className="tally__more-summary">Savings and baseline</summary>
        <div className="tally__more-body">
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
            <p className="tally__hint">
              What the run would cost without drafts: every shot at full quality, re-rolls
              included.
            </p>
            {tally.baseline_actual_formula !== null ? (
              <>
                <p className="tally__formula">{tally.baseline_actual_formula}</p>
                <p className="tally__hint">At approval (estimate), from the assumed re-roll rate:</p>
                <p className="tally__formula">{tally.baseline_formula}</p>
              </>
            ) : (
              <p className="tally__formula">{tally.baseline_formula}</p>
            )}
          </section>

          <div className="tally__group">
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
            <p className="tally__hint">
              How often a shot is expected to be rendered again because it missed. An
              assumption is a starting guess until 10 runs have finished.
            </p>
          </div>
        </div>
      </details>
    </section>
  );
}

function FigureRow({
  label,
  credits,
  basis,
  formula,
  swatch,
}: {
  label: string;
  credits: number;
  /** A colour key before the label, for a figure that has a hue (spent, saved). */
  swatch?: "spent" | "saved";
  /** The figure's basis; a closed run's forecast reads "forecast at approval". */
  basis?: Basis | "forecast at approval";
  formula?: string;
}) {
  return (
    <tr>
      <th scope="row">
        <span className="tally__figure-label">
          {/* A fixed slot, filled or empty, so every label starts at the same left edge. */}
          <span className="tally__swatch-slot" aria-hidden="true">
            {swatch && <span className={`swatch swatch--${swatch}`} />}
          </span>
          {label}
          {basis && <span className="tally__line-basis">{basis}</span>}
        </span>
        {formula && <span className="tally__figure-formula">{formula}</span>}
      </th>
      <td className="tally__number">{formatCredits(credits)}</td>
    </tr>
  );
}

/**
 * The signature strip. Its full width is the budget; segments run spent (ink), reserved
 * (yellow), forecast still to spend (grey), headroom (white). A red edge marks the hard
 * cap, and a forecast past the cap spills over that edge in red.
 */
export function BudgetMeter({ tally, budget }: { tally: MeterFigures; budget: number }) {
  const segments = meterSegments(tally, budget);
  const closed = tally.closed ?? false;
  // Real spend past the cap is only drawn up to the cap; say so instead of a smaller "Spent".
  const spentPastCap = tally.spent > segments.spent;
  // With no budget at all, everything is over the cap: draw the full spill.
  const overflowStyle = {
    "--over-share": budget > 0 ? `${(segments.overCap / budget) * 100}%` : "100%",
  } as CSSProperties;

  return (
    <figure className="meter">
      <div className="meter__frame">
        <div className="meter__track" role="img" aria-label={meterDescription(segments, budget, spentPastCap, closed)}>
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
        {/* Its own line, right edge under the red cap; a spill's size sits past the edge. */}
        <p className="meter__cap-line">
          <span className="meter__cap-label">Cap {formatCredits(budget)}</span>
          {segments.overCap > 0 && (
            <span className="meter__spill-label">+{formatCredits(segments.overCap)}</span>
          )}
        </p>
        <ul className="meter__legend">
          <LegendItem
            kind="spent"
            label={spentPastCap ? "Spent under cap" : "Spent"}
            credits={segments.spent}
          />
          <LegendItem kind="reserved" label="Reserved" credits={segments.reserved} />
          {!closed && (
            <LegendItem
              kind="forecast"
              label={segments.overCap > 0 ? "Forecast under cap" : "Forecast"}
              credits={segments.forecastLeft}
            />
          )}
          {segments.overCap > 0 ? (
            <LegendItem kind="over" label="Over cap" credits={segments.overCap} />
          ) : closed ? (
            <LegendItem kind="headroom" label="Left in budget" credits={segments.headroom} />
          ) : (
            <LegendItem
              kind="headroom"
              label="Headroom after forecast"
              credits={segments.headroom}
            />
          )}
        </ul>
        {!closed && segments.overCap === 0 && (
          <p className="meter__gloss">
            Headroom after forecast: what stays unspent if the forecast holds.
          </p>
        )}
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
