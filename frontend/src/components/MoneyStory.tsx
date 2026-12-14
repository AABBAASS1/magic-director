import type { ReactNode } from "react";
import type { ShotOut, Tally } from "../api/types";
import { formatCredits } from "../lib/format";
import { moneySentence } from "../lib/moneyStory";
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

/** What the saving means in one plain line; a negative one is said as what it is. */
function savedLine(tally: Tally): string {
  if (tally.saved > 0) return `${formatCredits(tally.saved)} saved against making it without drafts`;
  if (tally.saved === 0) return "The same as making it without drafts";
  return `${formatCredits(-tally.saved)} more than making it without drafts`;
}

/**
 * The run's money, calmly: one number (credits really spent) and one line saying what that
 * saved, then the action the screen wants taken, then the checkable subtraction and the
 * forecast check, with the plain sentence and the backend's formula one level deeper.
 */
export function MoneyStory({
  tally,
  shots,
  action,
}: {
  tally: Tally;
  shots: ShotOut[];
  /** The screen's one primary, placed right under the number. */
  action?: ReactNode;
}) {
  const sentence = moneySentence(tally, shots);
  if (sentence === null) return null;
  return (
    <section className="money" aria-labelledby="money-title">
      <h2 id="money-title" className="visually-hidden">
        What this run cost
      </h2>
      <p className="money__headline">
        <span className="num money__big">{formatCredits(tally.spent)}</span> credits spent
      </p>
      <p className={`money__saved${tally.saved > 0 ? "" : " money__saved--flat"}`}>{savedLine(tally)}</p>
      {action}
      <div className="money__checks">
        <BaselineCheck tally={tally} className="money__check" />
        <ForecastCheck tally={tally} className="money__check money__check--quiet" />
        <ShowTheMath>
          <p>{sentence}</p>
          {tally.baseline_actual_formula && <p>{tally.baseline_actual_formula}</p>}
        </ShowTheMath>
      </div>
    </section>
  );
}
