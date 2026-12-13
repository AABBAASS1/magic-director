import { type FormEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { raiseBudget } from "../api/client";
import type { RunOut } from "../api/types";
import { WHOLE_NUMBER, budgetErrorText } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./PauseNotice.css";

/**
 * A suggestion for the new budget that covers the next render: budget + needed − remaining.
 * Display only: the backend decides whether a raise is valid.
 */
function coveringBudget(run: RunOut, needed: number): number {
  const remaining = run.tally?.remaining ?? 0;
  return run.budget + needed - remaining;
}

/**
 * The run stopped at its hard cap (spec F6). Says what the next render needs and what is
 * left, and offers an explicit, confirmed raise. When the pause is a frozen ledger (the
 * provider charged more than it quoted) there is nothing to raise: the run is over.
 *
 * `onResumed` gets the run the backend answered with, so the screen can move to the step
 * the run resumed into.
 */
export function PauseNotice({
  run,
  onResumed,
}: {
  run: RunOut;
  onResumed: (resumed: RunOut) => Promise<void> | void;
}) {
  const pause = run.pause;
  const frozen = (run.tally?.overrun ?? 0) > 0 || pause?.needed == null;

  return (
    <section className="pause" aria-labelledby="pause-title">
      <h2 id="pause-title" className="pause__title">
        Paused at the budget cap
      </h2>
      {frozen ? (
        <>
          <p>{pause?.reason || "Spending on this run is frozen."}</p>
          <p>
            Nothing more will be spent on this run. <Link to="/">Start a new run</Link>
          </p>
        </>
      ) : (
        <RaiseForm run={run} needed={pause.needed ?? 0} onResumed={onResumed} />
      )}
    </section>
  );
}

function RaiseForm({
  run,
  needed,
  onResumed,
}: {
  run: RunOut;
  needed: number;
  onResumed: (resumed: RunOut) => Promise<void> | void;
}) {
  const [text, setText] = useState(String(coveringBudget(run, needed)));
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  // State lands on the next render; the ref blocks a second press before that.
  const sent = useRef(false);

  const typed = Number(text);
  const valid = text.trim() !== "" && Number.isInteger(typed);
  const remaining = run.tally?.remaining ?? 0;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (sent.current) return;
    if (!valid) {
      setError(WHOLE_NUMBER);
      return;
    }
    sent.current = true;
    setSending(true);
    setError(null);
    try {
      // confirm: true is the explicit consent the backend requires for a mid-run raise.
      const resumed = await raiseBudget(run.id, typed, true);
      await onResumed(resumed);
    } catch (caught) {
      setError(budgetErrorText(caught, "Not raised:"));
    } finally {
      sent.current = false;
      setSending(false);
    }
  }

  const label = valid
    ? `Raise budget to ${formatCredits(typed)} and continue`
    : "Raise budget and continue";

  return (
    <form className="pause__form" onSubmit={submit} noValidate>
      <p className="pause__need">
        The next render needs <span className="num">{formatCredits(needed)}</span> credits;{" "}
        <span className="num">{formatCredits(remaining)}</span> remain in the{" "}
        <span className="num">{formatCredits(run.budget)}</span> budget.
      </p>
      <div className="pause__row">
        <div className="field pause__field">
          <label className="field__label" htmlFor="raise-budget">
            New budget
          </label>
          <input
            id="raise-budget"
            className="input"
            type="number"
            inputMode="numeric"
            min={run.budget + 1}
            step={1}
            value={text}
            disabled={sending}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? "raise-hint raise-error" : "raise-hint"}
            onChange={(event) => {
              setText(event.target.value);
              setError(null);
            }}
          />
        </div>
        <button
          type="submit"
          className="button button--primary"
          disabled={sending}
          aria-busy={sending}
        >
          {sending ? "Raising…" : label}
        </button>
      </div>
      <p className="field__hint" id="raise-hint">
        Credits. Prefilled to cover the next render. Rendering resumes at once and still
        stops at the new cap.
      </p>
      {error && (
        <p className="field__error" id="raise-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
