import { type FormEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { raiseBudget } from "../api/client";
import type { PauseOut, RunOut } from "../api/types";
import { WHOLE_NUMBER, budgetErrorText } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./PauseNotice.css";

/** The step the pause interrupted, in the words the screens use. */
const STAGE_NAMES: Record<PauseOut["stage"], string> = {
  drafts: "drafts",
  full_quality: "full quality",
};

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
  const frozen =
    (run.tally?.overrun ?? 0) > 0 ||
    pause?.needed == null ||
    pause.cover_next_budget == null ||
    pause.cover_rest_budget == null;
  const stage = pause ? ` during ${STAGE_NAMES[pause.stage]}` : "";

  return (
    <section className="pause" aria-labelledby="pause-title">
      <h2 id="pause-title" className="pause__title">
        Paused at the budget cap{stage}
      </h2>
      {frozen || !pause ? (
        <>
          <p>{pause?.reason || "Spending on this run is frozen."}</p>
          <p>
            Nothing more will be spent on this run. <Link to="/">Start a new run</Link>
          </p>
        </>
      ) : (
        // A new pause (other amounts) starts a fresh form, so its choices are never stale.
        <RaiseForm
          key={`${run.budget}-${pause.cover_next_budget}-${pause.cover_rest_budget}`}
          run={run}
          needed={pause.needed ?? 0}
          coverNext={pause.cover_next_budget ?? 0}
          coverRest={pause.cover_rest_budget ?? 0}
          toFinish={pause.to_finish ?? 0}
          onResumed={onResumed}
        />
      )}
    </section>
  );
}

type Choice = "rest" | "next" | "other";

function RaiseForm({
  run,
  needed,
  coverNext,
  coverRest,
  toFinish,
  onResumed,
}: {
  run: RunOut;
  needed: number;
  /** Budget that covers only the next render (backend: spent + reserved + needed). */
  coverNext: number;
  /** Budget that covers the rest of the plan as forecast (backend). */
  coverRest: number;
  /** Forecast credits still to spend from now (backend); coverRest = committed + this. */
  toFinish: number;
  onResumed: (resumed: RunOut) => Promise<void> | void;
}) {
  // Covering the rest is the default: covering only the next render tends to pause again.
  const [choice, setChoice] = useState<Choice>("rest");
  const [other, setOther] = useState(String(coverRest));
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  // State lands on the next render; the ref blocks a second press before that.
  const sent = useRef(false);

  const twoChoices = coverRest !== coverNext;
  const typed = Number(other);
  const otherValid = other.trim() !== "" && Number.isInteger(typed);
  const amount = choice === "rest" ? coverRest : choice === "next" ? coverNext : typed;
  const valid = choice !== "other" || otherValid;
  const remaining = run.tally?.remaining ?? 0;
  const spent = run.tally?.spent ?? 0;
  const held = run.tally?.reserved ?? 0;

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
      const resumed = await raiseBudget(run.id, amount, true);
      await onResumed(resumed);
    } catch (caught) {
      setError(budgetErrorText(caught, "Not raised:"));
    } finally {
      sent.current = false;
      setSending(false);
    }
  }

  function pick(next: Choice) {
    setChoice(next);
    setError(null);
  }

  const label = valid
    ? `Raise budget to ${formatCredits(amount)} and continue`
    : "Raise budget and continue";

  return (
    <form className="pause__form" onSubmit={submit} noValidate>
      <p className="pause__need">
        The next render needs <span className="num">{formatCredits(needed)}</span> credits;{" "}
        <span className="num">{formatCredits(remaining)}</span> left in the{" "}
        <span className="num">{formatCredits(run.budget)}</span> budget.
      </p>
      <fieldset className="pause__choices" disabled={sending}>
        <legend className="field__label">New budget</legend>
        <label className="pause__choice">
          <input
            type="radio"
            name="raise-choice"
            checked={choice === "rest"}
            onChange={() => pick("rest")}
          />
          <span>
            Cover the rest of the plan: <span className="num">{formatCredits(coverRest)}</span>
            <span className="pause__choice-hint">
              New budget {formatCredits(coverRest)} = {formatCredits(spent)} spent
              {held > 0 && <> + {formatCredits(held)} held</>} + {formatCredits(toFinish)} still
              forecast.
            </span>
            <span className="pause__choice-hint">
              If the forecast holds, the run does not stop again.
            </span>
          </span>
        </label>
        {twoChoices && (
          <label className="pause__choice">
            <input
              type="radio"
              name="raise-choice"
              checked={choice === "next"}
              onChange={() => pick("next")}
            />
            <span>
              Cover the next render: <span className="num">{formatCredits(coverNext)}</span>
              <span className="pause__choice-hint">
                The smaller raise. The run may pause again at a later render.
              </span>
            </span>
          </label>
        )}
        <label className="pause__choice">
          <input
            type="radio"
            name="raise-choice"
            checked={choice === "other"}
            onChange={() => pick("other")}
          />
          <span>Another amount</span>
        </label>
        {choice === "other" && (
          <div className="field pause__field">
            <label className="field__label" htmlFor="raise-budget">
              Other budget
            </label>
            <input
              id="raise-budget"
              className="input"
              type="number"
              inputMode="numeric"
              min={run.budget + 1}
              step={1}
              value={other}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "raise-hint raise-error" : "raise-hint"}
              onChange={(event) => {
                setOther(event.target.value);
                setError(null);
              }}
            />
          </div>
        )}
      </fieldset>
      <div className="pause__row">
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
        Amounts are in credits. Rendering resumes at once and still stops at the new cap.
      </p>
      {error && (
        <p className="field__error" id="raise-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
