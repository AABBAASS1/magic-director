import type { CSSProperties } from "react";
import type { Basis, SavingsSource, Tally } from "../api/types";
import { formatCredits, formatRate } from "../lib/format";
import { type MeterFigures, meterDescription, meterSegments, shareOfBudget } from "./budgetMeter";
import { ForecastRing } from "./Charts";
import { ringFigure, ringVerdict } from "./chartMath";
import { ShowTheMath } from "./ShowTheMath";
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
  // The meter's legend shows headroom only while a forecast is still to come and fits.
  const ring = ringFigure(tally);
  const verdict = ringVerdict({
    value: ring.value,
    budget,
    closed: tally.closed,
    forecast: tally.predicted,
  });
  const warn = verdict === "Over budget" || verdict === "Needs more budget";
  const headroomShown = !tally.closed && meterSegments(tally, budget).overCap === 0;

  return (
    <section className="tally" aria-labelledby="tally-heading">
      <h2 id="tally-heading" className="tally__title">
        Tally
      </h2>

      {/* The forecast against the budget as a ring until credits are spent, then the
          spend; the figures below repeat it in words. */}
      <div className="tally__gauge">
        <ForecastRing forecast={ring.value} budget={budget} label={ring.label} warn={warn} />
        <div className="tally__gauge-text" aria-hidden="true">
          <span className="tally__gauge-figure num">{formatCredits(budget)}</span>
          <span className="tally__gauge-of">budget</span>
          <span
            className={`pill ${warn ? "pill--red" : verdict === "Finished" ? "pill--green" : "pill--neutral"}`}
          >
            {verdict}
          </span>
        </div>
      </div>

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
          {/* One name in every state (critique F4); its formula is in Show the math. */}
          <FigureRow label="Left in budget" credits={tally.remaining} />
        </tbody>
      </table>

      {showMonthlyShare && (
        <p className="tally__budget">
          Budget <span className="tally__number">{formatCredits(budget)}</span> ={" "}
          {Math.round((budget / monthlyCredits) * 100)}% of{" "}
          <span className="tally__number">{formatCredits(monthlyCredits)}</span> monthly credits
        </p>
      )}

      {/* Every formula behind the figures above, verbatim, one level deeper. */}
      <ShowTheMath>
        <p>
          <span className="math__term">Left in budget = budget − spent − held</span>
        </p>
        {headroomShown && <p>Headroom after forecast: what stays unspent if the forecast holds.</p>}

        <section className="tally__group" aria-labelledby="tally-savings-heading">
          <h3 id="tally-savings-heading" className="tally__subtitle">
            Savings by source
          </h3>
          {tally.savings.length === 0 ? (
            <p>No savings lines for this run.</p>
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
                  {line.note && <p>{line.note}</p>}
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="tally__group" aria-labelledby="tally-baseline-heading">
          <h3 id="tally-baseline-heading" className="tally__subtitle">
            Baseline
          </h3>
          <p>
            What the run would cost without drafts: every shot at full quality, re-rolls
            included.
          </p>
          {tally.baseline_actual_formula !== null ? (
            <>
              <p className="tally__formula">{tally.baseline_actual_formula}</p>
              <p>At approval (estimate), from the assumed re-roll rate:</p>
              <p className="tally__formula">{tally.baseline_formula}</p>
            </>
          ) : (
            <p className="tally__formula">{tally.baseline_formula}</p>
          )}
        </section>

        <div className="tally__group">
          <table className="tally__rate">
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
          <p>
            How often a shot is expected to be rendered again because it missed. An
            assumption is a starting guess until 10 runs have finished.
          </p>
        </div>
      </ShowTheMath>
    </section>
  );
}

function FigureRow({
  label,
  credits,
  basis,
  swatch,
}: {
  label: string;
  credits: number;
  /** A colour key before the label, for a figure that has a hue (spent, saved). */
  swatch?: "spent" | "saved";
  /** The figure's basis; a closed run's forecast reads "forecast at approval". */
  basis?: Basis | "forecast at approval";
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
      </th>
      <td className="tally__number">{formatCredits(credits)}</td>
    </tr>
  );
}

/**
 * The signature capsule. Its full width is the budget; gradient segments run spent
 * (graphite), reserved (yellow), forecast still to spend (grey), and the empty track is
 * headroom. A rounded red marker is the hard cap; a forecast past it spills on in red.
 */
export function BudgetMeter({
  tally,
  budget,
  legend = true,
  caption = true,
}: {
  tally: MeterFigures;
  budget: number;
  /** False before any run exists: every segment is zero, so a legend would be noise. */
  legend?: boolean;
  /** False for the compact summary: the capsule alone, its text alternative says the rest. */
  caption?: boolean;
}) {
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
          <span className="meter__fill">
            {segments.spent > 0 && (
              <span
                className="meter__segment meter__segment--spent"
                style={{ width: shareOfBudget(segments.spent, budget) }}
              />
            )}
            {segments.reserved > 0 && (
              <span
                className="meter__segment meter__segment--reserved"
                style={{ width: shareOfBudget(segments.reserved, budget) }}
              />
            )}
            {segments.forecastLeft > 0 && (
              <span
                className="meter__segment meter__segment--forecast"
                style={{ width: shareOfBudget(segments.forecastLeft, budget) }}
              />
            )}
          </span>
          {segments.overCap > 0 && <span className="meter__overflow" style={overflowStyle} />}
          <span className="meter__cap" />
        </div>
      </div>
      {caption && (
      <figcaption className="meter__caption" aria-hidden="true">
        {/* Its own line, right edge under the red cap; a spill's size sits past the edge. */}
        <p className="meter__cap-line">
          <span className="meter__cap-label">Cap {formatCredits(budget)}</span>
          {segments.overCap > 0 && (
            <span className="meter__spill-label">+{formatCredits(segments.overCap)}</span>
          )}
        </p>
        {legend && (
          <ul className="meter__legend">
            {/* Only what the strip draws gets a key: a zero spent or reserved has no segment. */}
            {segments.spent > 0 && (
              <LegendItem
                kind="spent"
                label={spentPastCap ? "Spent under cap" : "Spent"}
                credits={segments.spent}
              />
            )}
            {segments.reserved > 0 && (
              <LegendItem kind="reserved" label="Reserved" credits={segments.reserved} />
            )}
            {!closed && (
              <LegendItem
                kind="forecast"
                label={segments.overCap > 0 ? "Forecast under cap" : "Forecast"}
                credits={segments.forecastLeft}
              />
            )}
            {segments.overCap > 0 ? (
              <LegendItem kind="over" label="Forecast over cap" credits={segments.overCap} />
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
        )}
      </figcaption>
      )}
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
