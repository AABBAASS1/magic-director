import type { ShotOut, Tally } from "../api/types";
import { formatCredits } from "../lib/format";
import { moneySentence } from "../lib/moneyStory";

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

/** The saving in two or three words; a zero or negative one is said as what it is. */
function savedWords(tally: Tally): string {
  if (tally.saved > 0) return `Saved ${formatCredits(tally.saved)}`;
  if (tally.saved === 0) return "Same as without drafts";
  return `${formatCredits(-tally.saved)} more than without drafts`;
}

/**
 * The run's money in one line: "Spent 1,685 · Saved 336". The checkable subtraction, the
 * forecast check and the backend's sentence and formula live in the receipt (MoneyDetail).
 */
export function MoneyLine({ tally }: { tally: Tally }) {
  return (
    <p className="money__line">
      <span>
        Spent <span className="num money__spent">{formatCredits(tally.spent)}</span>
      </span>
      <span className="money__sep" aria-hidden="true">
        ·
      </span>
      <span className={tally.saved > 0 ? "money__saved" : "money__saved money__saved--flat"}>
        {savedWords(tally)}
      </span>
    </p>
  );
}

/** The receipt's money: the subtraction, the forecast check, the plain sentence, the formula. */
export function MoneyDetail({ tally, shots }: { tally: Tally; shots: ShotOut[] }) {
  const sentence = moneySentence(tally, shots);
  return (
    <div className="money__checks">
      <BaselineCheck tally={tally} className="money__check" />
      <ForecastCheck tally={tally} className="money__check money__check--quiet" />
      {sentence && <p className="money__sentence">{sentence}</p>}
      {tally.baseline_actual_formula && (
        <p className="money__formula">{tally.baseline_actual_formula}</p>
      )}
      {/* Where the saving came from: each line's formula, the backend's, verbatim. */}
      {tally.savings.map((line) => (
        <p key={line.source} className="money__formula">
          {line.formula}
        </p>
      ))}
    </div>
  );
}
