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
 * The tally folded to one line: what the run is forecast to cost (or has spent) of the
 * budget, a capsule meter, and Open. The full panel, with the figures and the formulas,
 * only appears when asked for, so a screen has one headline number and one place for math.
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
          </span>
          <span className="tallysum__label">{ring.label}</span>
        </p>
        <div className="tallysum__meter">
          <BudgetMeter tally={tally} budget={budget} legend={false} caption={false} />
        </div>
        <button
          type="button"
          className="button button--small tallysum__toggle"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen((was) => !was)}
        >
          {open ? "Close" : "Open"}
        </button>
      </div>
      <div id={panelId} className="tallysum__panel">
        {open && <TallyPanel tally={tally} budget={budget} monthlyCredits={monthlyCredits} />}
      </div>
    </div>
  );
}
