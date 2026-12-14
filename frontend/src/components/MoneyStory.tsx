import type { ShotOut, Tally } from "../api/types";
import { formatCredits } from "../lib/format";
import { moneySentence } from "../lib/moneyStory";
import { SavingsBars } from "./Charts";
import { ShowTheMath } from "./ShowTheMath";

/**
 * "2,016 baseline (actual) − 1,680 spent = 336 saved": the after-run saving as one
 * subtraction anyone can redo. All three numbers come from the backend's tally; the
 * backend guarantees baseline_actual − spent = saved, so nothing is computed here.
 */
export function BaselineCheck({ tally, className }: { tally: Tally; className?: string }) {
  if (tally.baseline_actual === null) return null;
  return (
    <p className={className ?? "money-check"}>
      <span className="num">{formatCredits(tally.baseline_actual)}</span> baseline (actual) −{" "}
      <span className="num">{formatCredits(tally.spent)}</span> spent ={" "}
      <span className="num">{formatCredits(tally.saved)}</span> saved
    </p>
  );
}

/**
 * "1,680 actual vs 1,872 forecast: 192 under" (critique F2). Both figures are the
 * backend's (tally.spent and tally.predicted, the forecast at approval); the difference
 * is one display-only subtraction of the two, so it can be checked at a glance.
 */
export function ForecastCheck({ tally, className }: { tally: Tally; className?: string }) {
  const difference = tally.spent - tally.predicted;
  let verdict = "on forecast";
  if (difference < 0) verdict = `${formatCredits(-difference)} under`;
  if (difference > 0) verdict = `${formatCredits(difference)} over`;
  return (
    <p className={className ?? "money-check"}>
      <span className="num">{formatCredits(tally.spent)}</span> actual vs{" "}
      <span className="num">{formatCredits(tally.predicted)}</span> forecast: {verdict}
    </p>
  );
}

/**
 * The subtraction and the forecast check up front, as a labelled region of a screen; the
 * plain sentence and the backend's baseline formula sit one level deeper.
 */
export function MoneyStory({ tally, shots }: { tally: Tally; shots: ShotOut[] }) {
  const sentence = moneySentence(tally, shots);
  if (sentence === null) return null;
  return (
    <section className="money" aria-labelledby="money-title">
      <h2 id="money-title" className="money__title">
        What this run cost
      </h2>
      {tally.baseline_actual !== null && (
        <SavingsBars baseline={tally.baseline_actual} spent={tally.spent} saved={tally.saved} />
      )}
      <BaselineCheck tally={tally} className="money__check" />
      <ForecastCheck tally={tally} className="money__check money__check--quiet" />
      <ShowTheMath>
        <p>{sentence}</p>
        {tally.baseline_actual_formula && <p>{tally.baseline_actual_formula}</p>}
      </ShowTheMath>
    </section>
  );
}
