import { type FormEvent, type Ref, useId, useRef, useState } from "react";
import { cancelEdit, checkBalance, confirmEdit, removeShot, requestEdit, takeCut } from "../api/client";
import type { EditOut, RunOut } from "../api/types";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import { Progress } from "./Progress";
import "./EditVideo.css";

const REQUEST_MAX = 500;
const PROMPT_MAX = 1000;

export interface EditVideoProps {
  run: RunOut;
  /** The shot the words are about; null lets the words decide. */
  chosen: string | null;
  onChoose: (shotId: string | null) => void;
  refresh: () => Promise<void>;
  /** The box to type in, so pressing a shot on the canvas can put the cursor there. */
  box?: Ref<HTMLTextAreaElement>;
  /** Typing has started: the video holds still, so what is shown stays what is changed. */
  onType?: () => void;
  /** The shot the player is on, a hint for words like "this". */
  onScreen?: () => string | null;
}

/** One call at a time; a refusal is kept as a sentence to show. */
function useSend(refresh: () => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sending = useRef(false);

  async function send(work: () => Promise<RunOut>): Promise<boolean> {
    if (sending.current) return false;
    sending.current = true;
    setBusy(true);
    setError(null);
    let sent = false;
    try {
      await work();
      sent = true;
    } catch (caught) {
      setError(sentence(errorText(caught)));
    }
    try {
      // Also after a refusal: the price or the edit itself may have moved.
      await refresh();
    } finally {
      sending.current = false;
      setBusy(false);
    }
    return sent;
  }

  return { busy, error, send };
}

/**
 * Change the finished video in words, one shot at a time or all of it. A look (darker,
 * warmer) is free and applied at once. A change to what happens has to be bought, so it
 * comes back as a prompt and a price, and nothing is spent before the press on that price.
 */
export function EditVideo({ run, chosen, onChoose, refresh, box, onType, onScreen }: EditVideoProps) {
  const { edit } = run;
  const { busy, error, send } = useSend(refresh);

  return (
    <section className="edit" aria-label="Change the video">
      {edit?.status === "rendering" ? (
        <Remaking run={run} edit={edit} />
      ) : edit?.status === "proposed" ? (
        <Proposal key={edit.id} run={run} edit={edit} busy={busy} send={send} />
      ) : (
        <Ask run={run} chosen={chosen} onChoose={onChoose} busy={busy} send={send} box={box} onType={onType} onScreen={onScreen} />
      )}
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
      {!busy && !error && (edit?.status === "refused" || edit?.status === "failed") && edit.message && (
        <p className="edit__message" role="status">
          {edit.message}
        </p>
      )}
      <Versions run={run} busy={busy || edit?.status === "rendering"} send={send} />
    </section>
  );
}

type Send = (work: () => Promise<RunOut>) => Promise<boolean>;

function Ask({
  run,
  chosen,
  onChoose,
  busy,
  send,
  box,
  onType,
  onScreen,
}: Pick<EditVideoProps, "run" | "chosen" | "onChoose" | "box" | "onType" | "onScreen"> & { busy: boolean; send: Send }) {
  const group = useId();
  const [text, setText] = useState("");
  const request = text.trim();
  const shots = run.shots.filter(({ removed }) => !removed);
  const shot = shots.find(({ id }) => id === chosen);
  const options = [
    { id: null as string | null, name: "Auto, your words pick the shot", text: "Auto" },
    ...shots.map(({ id, index }) => ({ id, name: `Shot ${index + 1}`, text: `${index + 1}` })),
  ];

  async function ask() {
    if (request === "" || busy) return;
    if (await send(() => requestEdit(run.id, request, chosen, onScreen?.() ?? null))) setText("");
  }

  return (
    <form
      className="edit__form"
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        void ask();
      }}
    >
      <fieldset className="edit__shots" disabled={busy}>
        <legend className="edit__title">Change the video</legend>
        <div className="segmented">
          {options.map((option) => (
            <label key={option.name} className="segmented__option">
              <input
                type="radio"
                name={group}
                aria-label={option.name}
                checked={option.id === chosen}
                onChange={() => onChoose(option.id)}
              />
              <span className="segmented__label">{option.text}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <textarea
        ref={box}
        className="textarea"
        rows={2}
        maxLength={REQUEST_MAX}
        aria-label={shot ? `Change shot ${shot.index + 1}` : "Change the video"}
        placeholder="Edit something"
        value={text}
        disabled={busy}
        onFocus={onType}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
          event.preventDefault();
          void ask();
        }}
      />
      <p className="edit__actions">
        <button type="submit" className="button button--small" disabled={busy || request === ""} aria-busy={busy}>
          {busy ? "Thinking…" : shot ? `Change shot ${shot.index + 1}` : "Change it"}
        </button>
        {shot && shots.length > 1 && (
          <button
            type="button"
            className="text-action"
            disabled={busy}
            onClick={() =>
              void send(() => removeShot(run.id, shot.id)).then((gone) => {
                if (gone) onChoose(null);
              })
            }
          >
            Delete shot {shot.index + 1}
          </button>
        )}
      </p>
    </form>
  );
}

function shotsText(edit: EditOut): string {
  return edit.shots.length === 1 ? `shot ${edit.shots[0].number}` : `${edit.shots.length} shots`;
}

function Proposal({ run, edit, busy, send }: { run: RunOut; edit: EditOut; busy: boolean; send: Send }) {
  // Only what the user typed over: the rest is the server's to fill in.
  const [typed, setTyped] = useState<Record<string, string>>({});
  const prompts = Object.fromEntries(
    edit.shots
      .filter(({ shot_id, prompt }) => typed[shot_id] !== undefined && typed[shot_id].trim() !== prompt)
      .map(({ shot_id }) => [shot_id, typed[shot_id].trim()]),
  );
  const short = edit.balance != null && edit.balance < edit.quote;
  const empty = Object.values(prompts).includes("");

  return (
    <div className="edit__form" role="group" aria-label="Suggested change">
      <h2 className="edit__title">{edit.request}</h2>
      {edit.message && <p className="edit__found">Found: {edit.message}</p>}
      <div className="edit__prompts">
        {edit.shots.map((shot) => (
          <div key={shot.shot_id} className="edit__prompt">
            <label className="field">
              <span className="field__label">Shot {shot.number} prompt</span>
              <textarea
                className="textarea edit__words"
                rows={edit.shots.length === 1 ? 5 : 3}
                maxLength={PROMPT_MAX}
                value={typed[shot.shot_id] ?? shot.prompt}
                disabled={busy}
                onChange={(event) => setTyped({ ...typed, [shot.shot_id]: event.target.value })}
              />
            </label>
            {shot.picture && <p className="field__hint">New opening picture: {shot.picture}</p>}
          </div>
        ))}
      </div>
      {short && (
        <p className="edit__cap" role="status">
          You have {formatCredits(edit.balance ?? 0)} Magic Hour credits. This needs {formatCredits(edit.quote)}.
        </p>
      )}
      {!short && edit.new_cap !== null && (
        <p className="edit__cap">
          Raises this video's cap from {formatCredits(run.budget)} to {formatCredits(edit.new_cap)}.
        </p>
      )}
      <p className="edit__actions">
        {short ? (
          <button
            type="button"
            className="button button--primary"
            disabled={busy}
            aria-busy={busy}
            onClick={() => void send(() => checkBalance(run.id, edit.id))}
          >
            Check credits again
          </button>
        ) : (
          <button
            type="button"
            className="button button--primary"
            disabled={busy || empty}
            aria-busy={busy}
            aria-label={`Remake ${shotsText(edit)}, ${formatCredits(edit.quote)} credits`}
            onClick={() =>
              void send(() => confirmEdit(run.id, edit.id, { quote: edit.quote, new_cap: edit.new_cap, prompts }))
            }
          >
            Remake {shotsText(edit)}
            <span className="price num">{formatCredits(edit.quote)}</span>
          </button>
        )}
        <button
          type="button"
          className="text-action"
          disabled={busy}
          onClick={() => void send(() => cancelEdit(run.id, edit.id))}
        >
          Cancel
        </button>
      </p>
    </div>
  );
}

function Remaking({ run, edit }: { run: RunOut; edit: EditOut }) {
  const what = edit.shots.length === 0 ? "Changing the look" : `Remaking ${shotsText(edit)}`;
  return (
    <div className="edit__form">
      <h2 className="edit__title">{what}</h2>
      {run.progress && <Progress percent={run.progress.percent} label={what} />}
    </div>
  );
}

/** Every version is kept, so a change that made it worse is one press to undo. */
function Versions({ run, busy, send }: { run: RunOut; busy: boolean; send: Send }) {
  if (run.cuts.length < 2) return null;
  const current = run.cuts.find((cut) => cut.current);
  return (
    <div className="edit__versions" role="group" aria-label="Versions">
      <span className="field__label">Version</span>
      <span className="edit__cuts">
        {run.cuts.map((cut) => (
          <button
            key={cut.id}
            type="button"
            className="edit__cut num"
            aria-label={`Version ${cut.number}: ${cut.note}`}
            aria-pressed={cut.current}
            disabled={busy}
            onClick={() => {
              if (!cut.current) void send(() => takeCut(run.id, cut.id));
            }}
          >
            {cut.number}
          </button>
        ))}
      </span>
      {current && <span className="edit__note">{current.note}</span>}
    </div>
  );
}
