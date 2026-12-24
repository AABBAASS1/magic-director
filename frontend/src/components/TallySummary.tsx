import { useId, useState } from "react";
import type { Tally } from "../api/types";
import { formatCredits } from "../lib/format";
import { ringFigure } from "./chartMath";
import { BudgetMeter, TallyPanel } from "./TallyPanel";
import "./TallySummary.css";

export interface TallySummaryProps {
  tally: Tally;
  budget: number;
  monthlyCredits?: number;
}

/**
 * The run's credits in one line: a figure, a bar with the cap at its end, and the whole
 * line opens the full panel, where the other figures and the formulas are.
 */
export function TallySummary({ tally, budget, monthlyCredits }: TallySummaryProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const ring = ringFigure(tally);

  return (
    <div className="tallysum">
      <div className="tallysum__row">
        <p className="tallysum__line">
          <span className="num tallysum__figure">
            {`${formatCredits(ring.value)} of ${formatCredits(budget)} credits`}
          </span>{" "}
          <span className="tallysum__label">{ring.label}</span>
        </p>
        <div className="tallysum__meter">
          <BudgetMeter tally={tally} budget={budget} legend={false} caption={false} />
        </div>
        <button
          type="button"
          className="tallysum__toggle"
          aria-expanded={open}
          aria-controls={panelId}
          aria-label={open ? "Close credit details" : "Open credit details"}
          onClick={() => setOpen((was) => !was)}
        >
          <svg viewBox="0 0 12 12" aria-hidden="true">
            <path d="M3 4.5 6 7.5l3-3" />
          </svg>
        </button>
      </div>
      <div id={panelId} className="tallysum__panel">
        {open && <TallyPanel tally={tally} budget={budget} monthlyCredits={monthlyCredits} />}
      </div>
    </div>
  );
}
