import { useId } from "react";
import { formatCredits } from "../lib/format";
import {
  type ShotCost,
  type RingLabel,
  budgetPercent,
  ringDescription,
  savingsDescription,
  savingsShares,
  shotCostDescription,
  shotCostScale,
} from "./chartMath";
import "./Charts.css";

const RING_RADIUS = 46;
const RING_LENGTH = 2 * Math.PI * RING_RADIUS;

/**
 * A ring of the budget: how much of it the forecast (or, once spending starts, the spend)
 * uses, the percent in the centre and the word for which one under it.
 * Blue while it fits; the whole ring turns red once the forecast passes the cap.
 */
export function ForecastRing({
  forecast,
  budget,
  label = "forecast",
  warn = false,
}: {
  /** The figure the ring draws: the forecast, or what was spent (see ringFigure). */
  forecast: number;
  budget: number;
  label?: RingLabel;
  /** Red even below the cap, when the rest of the plan will not fit in the budget. */
  warn?: boolean;
}) {
  const gradientId = `ring-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const percent = budgetPercent(forecast, budget);
  const over = warn || forecast > budget;
  const share = Math.min(1, Math.max(0, percent / 100));
  return (
    <figure className="ring" role="img" aria-label={ringDescription(forecast, budget, label)}>
      <svg className="ring__svg" viewBox="0 0 120 120" aria-hidden="true">
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            {over ? (
              <>
                <stop offset="0%" stopColor="#ff8a83" />
                <stop offset="100%" stopColor="#ff6159" />
              </>
            ) : (
              <>
                <stop offset="0%" stopColor="#7dbcff" />
                <stop offset="100%" stopColor="#4da3ff" />
              </>
            )}
          </linearGradient>
        </defs>
        <circle className="ring__track" cx="60" cy="60" r={RING_RADIUS} />
        <circle
          className="ring__arc"
          cx="60"
          cy="60"
          r={RING_RADIUS}
          stroke={`url(#${gradientId})`}
          strokeDasharray={RING_LENGTH}
          strokeDashoffset={RING_LENGTH * (1 - share)}
        />
      </svg>
      <span className={`ring__centre${over ? " ring__centre--over" : ""}`} aria-hidden="true">
        <span className="ring__percent num">{percent}%</span>
        <span className="ring__unit">{label}</span>
      </span>
    </figure>
  );
}

/**
 * Without drafts vs spent: two rounded bars on one scale, the gap between them marked
 * green when drafting saved credits. All three figures are the backend's tally.
 */
export function SavingsBars({
  baseline,
  spent,
  saved,
}: {
  baseline: number;
  spent: number;
  saved: number;
}) {
  const shares = savingsShares(baseline, spent);
  return (
    <figure
      className="savings"
      role="img"
      aria-label={savingsDescription(baseline, spent, saved)}
    >
      <div className="savings__row" aria-hidden="true">
        <span className="savings__label">Without drafts</span>
        <span className="savings__track">
          <span
            className="savings__bar savings__bar--baseline"
            style={{ width: `${shares.baseline * 100}%` }}
          />
        </span>
        <span className="savings__value num">{formatCredits(baseline)}</span>
      </div>
      <div className="savings__row" aria-hidden="true">
        <span className="savings__label">Spent</span>
        <span className="savings__track">
          <span
            className="savings__bar savings__bar--spent"
            style={{ width: `${shares.spent * 100}%` }}
          />
          {saved > 0 && (
            <span
              className="savings__gap"
              style={{
                left: `${shares.spent * 100}%`,
                width: `${(shares.baseline - shares.spent) * 100}%`,
              }}
            />
          )}
        </span>
        <span className="savings__value num">{formatCredits(spent)}</span>
      </div>
      {saved > 0 && (
        <figcaption className="savings__saved" aria-hidden="true">
          <span className="savings__saved-key" />
          <span className="num">{formatCredits(saved)}</span> saved
        </figcaption>
      )}
    </figure>
  );
}

/**
 * Each shot's cost, seen rather than read: a teal draft segment and a blue full-quality
 * segment per shot, on one scale. The figures beside each bar are the forecast's.
 */
export function ShotCostBars({ shots }: { shots: ShotCost[] }) {
  const scale = shotCostScale(shots);
  return (
    <figure className="shotcost" role="img" aria-label={shotCostDescription(shots)}>
      <ul className="shotcost__list" aria-hidden="true">
        {shots.map((shot) => (
          <li key={shot.index} className="shotcost__row">
            <span className="shotcost__name">Shot {shot.index + 1}</span>
            <span className="shotcost__track">
              {shot.draft > 0 && (
                <span
                  className="shotcost__bar shotcost__bar--drafts"
                  style={{ width: `${(shot.draft / scale) * 100}%` }}
                />
              )}
              <span
                className="shotcost__bar shotcost__bar--full-quality"
                style={{ width: `${(shot.final / scale) * 100}%` }}
              />
            </span>
            <span className="shotcost__value num">{formatCredits(shot.draft + shot.final)}</span>
          </li>
        ))}
      </ul>
      <figcaption className="shotcost__key" aria-hidden="true">
        <span>
          <span className="dot dot--drafts" /> Draft
        </span>
        <span>
          <span className="dot dot--full-quality" /> Full quality
        </span>
      </figcaption>
    </figure>
  );
}
