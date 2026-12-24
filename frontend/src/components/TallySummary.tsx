import { useId, useState } from "react";
import type { Tally } from "../api/types";
import { formatCredits } from "../lib/format";
import { ringFigure } from "./chartMath";
import { TallyPanel } from "./TallyPanel";
import "./TallySummary.css";

export interface TallySummaryProps {
  tally: Tally;
  budget: number;
  monthlyCredits?: number;
}

/**
 * The run's credits in one line: "773 of 2,500 credits". Pressing it opens the full panel,
 * where the meter, the other figures and the formulas are.
 */
export function TallySummary({ tally, budget, monthlyCredits }: TallySummaryProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const ring = ringFigure(tally);

  return (
    <div className="tallysum">
      <div className="tallysum__row">
        <button
          type="button"
          className="tallysum__toggle"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((was) => !was)}
        >
          <span className="num">{`${formatCredits(ring.value)} of ${formatCredits(budget)} credits`}</span>
          <span className="visually-hidden">{ring.label}, details</span>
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
