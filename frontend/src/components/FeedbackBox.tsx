import { type FormEvent, type ReactNode, useId, useRef, useState } from "react";
import { ApiError } from "../api/client";
import type { PromptChangeOut, ShotOut } from "../api/types";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import { type DiffPart, joinParts, wordDiff } from "../lib/wordDiff";
import "./FeedbackBox.css";

const FEEDBACK_MAX = 500;

export interface FeedbackBoxProps {
  shot: ShotOut;
  /** False while the shot renders or review is over: the box then only reads. */
  enabled: boolean;
  /** One LLM call, zero credits. A refusal is thrown and shown. */
  onPropose: (feedback: string) => Promise<void>;
  /** Spends the quoted credits. A 409 (the price moved) is thrown after the run is re-read. */
  onConfirm: (change: PromptChangeOut) => Promise<void>;
  onCancel: (change: PromptChangeOut) => Promise<void>;
  /** The shot was flagged: its fix is the screen's one primary action. */
  primary?: boolean;
  /** The other way out of a suggestion, drawn beside Apply: keeping the shot as it is. */
  beside?: ReactNode;
}

/** A prompt's words, with the changed ones marked: struck when removed, highlighted when added. */
function Marked({ parts }: { parts: DiffPart[] }) {
  return (
    <>
      {parts.map((part, index) => {
        const word = part.kind === "added" ? <ins>{part.text}</ins> : part.kind === "removed" ? <del>{part.text}</del> : part.text;
        return (
          // The diff is rebuilt from the text each render, so an index is a stable key.
          <span key={index}>
            {index > 0 && !/^[,.;:!?…]+$/.test(part.text) && " "}
            {word}
          </span>
        );
      })}
    </>
  );
}

/**
 * Only the words that changed, as short runs: "the product in use clearly in frame". Runs
 * that are apart in the prompt are joined with an ellipsis, so nothing reads as one phrase
 * that was not one.
 */
function changedRuns(parts: DiffPart[], kind: "added" | "removed"): string {
  const runs: DiffPart[][] = [];
  let current: DiffPart[] = [];
  for (const part of parts) {
    if (part.kind === kind) current.push(part);
    else if (current.length > 0) {
      runs.push(current);
      current = [];
    }
  }
  if (current.length > 0) runs.push(current);
  return runs
    .map((run) => joinParts(run).replace(/^[,.;:!?…\s]+|[,.;:!?…\s]+$/g, ""))
    .filter((text) => text !== "")
    .join(" … ");
}

/** Applied and cancelled rewrites, spoken here; the receipt shows them once the video is done. */
function History({ history }: { history: PromptChangeOut[] }) {
  const done = history.filter((change) => change.status !== "proposed");
  if (done.length === 0) return null;
  return (
    <ul className="visually-hidden" aria-label="Earlier changes to this shot">
      {done.map((change) => (
        <li key={change.id}>
          {change.status === "applied" ? "Changed" : "Kept the old prompt"}:{" "}
          {change.source === "check" ? "the suggested fix" : change.feedback}
        </li>
      ))}
    </ul>
  );
}

/**
 * Per-shot feedback: type what to change (free), read the old and new prompt and the
 * re-roll price, then confirm or cancel. Nothing is spent before the confirm, and the
 * confirm sends the price that was shown.
 */
export function FeedbackBox({
  shot,
  enabled,
  onPropose,
  onConfirm,
  onCancel,
  primary = false,
  beside,
}: FeedbackBoxProps) {
  const inputId = useId();
  const hintId = useId();
  const [text, setText] = useState("");
  // The box starts as one quiet button, so a row of shots is not a row of empty fields.
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<"propose" | "confirm" | "cancel" | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The price the user last pressed Re-roll on, when the server answered 409.
  const [heldConflict, setConflict] = useState<{ id: string; tried: number; message: string } | null>(null);
  const sending = useRef(false);

  const proposal = shot.proposal;
  // A conflict belongs to the proposal it was raised on; a different proposal starts clean.
  const conflict = heldConflict !== null && heldConflict.id === proposal?.id ? heldConflict : null;
  const diff = proposal ? wordDiff(proposal.old_prompt, proposal.new_prompt) : null;
  const trimmed = text.trim();

  async function run(kind: "propose" | "confirm" | "cancel", work: () => Promise<void>) {
    if (sending.current) return;
    sending.current = true;
    setBusy(kind);
    setError(null);
    try {
      await work();
    } catch (caught) {
      if (kind === "confirm" && caught instanceof ApiError && caught.status === 409 && proposal) {
        setConflict({ id: proposal.id, tried: proposal.quote, message: caught.message });
      } else {
        const what = { propose: "No change was suggested.", confirm: "Not re-rolled.", cancel: "Not cancelled." }[kind];
        setError(`${what} ${sentence(errorText(caught))}`);
      }
    } finally {
      sending.current = false;
      setBusy(null);
    }
  }

  function propose(event: FormEvent) {
    event.preventDefault();
    if (!enabled || trimmed === "" || busy) return;
    void run("propose", async () => {
      await onPropose(trimmed);
      setText("");
      setOpen(false);
    });
  }

  if (proposal) {
    const priceMoved = conflict !== null && conflict.tried !== proposal.quote;
    const added = diff ? changedRuns(diff.after, "added") : "";
    const removed = diff ? changedRuns(diff.before, "removed") : "";
    const applyWord = proposal.source === "check" ? "Apply fix" : "Apply change";
    return (
      <div className="fb">
        <div className="fb__proposal" role="group" aria-label="Suggested change">
          <h3 className={proposal.source === "check" ? "visually-hidden" : "fb__title"}>
            {proposal.source === "check" ? "Suggested fix" : `You asked: ${proposal.feedback}`}
          </h3>
          {/* Only the changed words by default; the whole prompt is one tap deeper. */}
          {added && (
            <p className="fb__change">
              <span className="visually-hidden">Adds</span> <ins>{added}</ins>
            </p>
          )}
          {removed && (
            <p className="fb__change">
              <span className="visually-hidden">Drops</span> <del>{removed}</del>
            </p>
          )}
          {priceMoved && (
            <p className="field__hint fb__moved" role="alert">
              The price changed to {formatCredits(proposal.quote)}. Press {applyWord} again.
            </p>
          )}
          {conflict !== null && !priceMoved && (
            <p className="field__error" role="alert">
              {sentence(conflict.message)}
            </p>
          )}
          <div className="fb__actions">
            <button
              type="button"
              className={`button button--small ${primary ? "button--primary" : ""}`}
              disabled={!enabled || busy !== null}
              aria-busy={busy === "confirm"}
              aria-label={`${applyWord}, ${formatCredits(proposal.quote)} credits`}
              onClick={() =>
                void run("confirm", async () => {
                  await onConfirm(proposal);
                  setConflict(null);
                })
              }
            >
              {applyWord}
              <span className="price num">{formatCredits(proposal.quote)}</span>
            </button>
            {beside}
          </div>
          {error && (
            <p className="field__error" role="alert">
              {error}
            </p>
          )}
          <div className="fb__more">
            <details className="fb__full">
              <summary className="fb__see">See prompt</summary>
              <p className="fb__why">{proposal.reason}</p>
              <div className="fb__prompt">
                <span className="fb__tag">Before</span>
                <p className="fb__old">{diff && <Marked parts={diff.before} />}</p>
              </div>
              <div className="fb__prompt">
                <span className="fb__tag">After</span>
                <p className="fb__new">{diff && <Marked parts={diff.after} />}</p>
              </div>
            </details>
            <button
              type="button"
              className="text-action fb__cancel"
              disabled={!enabled || busy !== null}
              onClick={() =>
                void run("cancel", async () => {
                  await onCancel(proposal);
                  setConflict(null);
                })
              }
            >
              Cancel
            </button>
          </div>
        </div>
        <History history={shot.history} />
      </div>
    );
  }

  if (!open) {
    return (
      <div className="fb">
        <button
          type="button"
          className="button button--small button--quiet"
          disabled={!enabled}
          onClick={() => setOpen(true)}
        >
          Change
          <span className="visually-hidden"> shot {shot.index + 1}</span>
        </button>
        {error && (
          <p className="field__error" role="alert">
            {error}
          </p>
        )}
        <History history={shot.history} />
      </div>
    );
  }

  return (
    <div className="fb fb--open">
      <form className="fb__form" onSubmit={propose}>
        <label className="visually-hidden" htmlFor={inputId}>
          What should change?
        </label>
        <div className="fb__row">
          <input
            id={inputId}
            className="input fb__input"
            type="text"
            value={text}
            maxLength={FEEDBACK_MAX}
            placeholder="What should change?"
            disabled={!enabled || busy !== null}
            aria-describedby={hintId}
            // oxlint-disable-next-line jsx-a11y/no-autofocus -- focus follows the press that opened it
            autoFocus
            onChange={(event) => setText(event.target.value)}
          />
          <button
            type="submit"
            className="button button--small"
            disabled={!enabled || trimmed === "" || busy !== null}
            aria-busy={busy === "propose"}
          >
            {busy === "propose" ? "Thinking…" : "Suggest"}
          </button>
          <button type="button" className="text-action" disabled={busy !== null} onClick={() => setOpen(false)}>
            Close
          </button>
        </div>
        <p className="visually-hidden" id={hintId}>
          Free. Nothing renders until you OK the price.
        </p>
      </form>
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
      <History history={shot.history} />
    </div>
  );
}
