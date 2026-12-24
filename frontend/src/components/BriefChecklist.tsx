import { type FormEvent, useId, useRef, useState } from "react";
import type { AvoidItem, Brief, MustShow } from "../api/types";
import "./BriefChecklist.css";

const MUST_SHOW_MAX = 5;
const AVOID_MAX = 5;
const ITEM_MAX = 80;
const SUBJECT_MAX = 120;

export interface BriefChecklistProps {
  brief: Brief;
  /** False once the plan is approved: the brief is then only read. */
  editable: boolean;
  /** Saves the brief; a refusal is thrown and its message is shown, edits kept. */
  onSave: (brief: Brief) => Promise<void>;
}

/** The brief's text, with a pencil-free inline edit: press the text to change it. */
function InlineText({
  value,
  label,
  maxLength,
  editable,
  onCommit,
  className,
}: {
  value: string;
  label: string;
  maxLength: number;
  editable: boolean;
  onCommit: (value: string) => void;
  className?: string;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);

  if (!editable) return <span className={className}>{value}</span>;

  if (editing) {
    const commit = () => {
      setEditing(false);
      const next = draft.trim();
      // An emptied field means "never mind": the old text stays.
      if (next && next !== value) onCommit(next);
    };
    return (
      <input
        className={`brief__edit ${className ?? ""}`}
        aria-label={label}
        value={draft}
        maxLength={maxLength}
        // oxlint-disable-next-line jsx-a11y/no-autofocus -- focus follows the press that opened it
        autoFocus
        size={Math.max(draft.length, 8)}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            commit();
          }
          if (event.key === "Escape") {
            setDraft(value);
            setEditing(false);
          }
        }}
      />
    );
  }

  return (
    <button
      type="button"
      className={`brief__text ${className ?? ""}`}
      aria-label={`Edit ${value}`}
      onClick={() => {
        setDraft(value);
        setEditing(true);
      }}
    >
      {value}
      <svg className="brief__pencil" viewBox="0 0 12 12" aria-hidden="true">
        <path d="M2 10l.6-2.4L8.2 2a1 1 0 011.4 0l.4.4a1 1 0 010 1.4L4.4 9.4z" />
      </svg>
    </button>
  );
}

function ChipList({
  title,
  heading,
  itemName,
  items,
  max,
  editable,
  addLabel,
  placeholder,
  pending,
  onPending,
  onChange,
}: {
  title: string;
  /** A visible label for the group, where the section heading does not already say it. */
  heading?: string;
  /** What one item is called to a screen reader: "Must show item 1". */
  itemName: string;
  items: string[];
  max: number;
  editable: boolean;
  addLabel: string;
  placeholder: string;
  /** Text typed in the Add field and not yet added; Save includes it. */
  pending: string;
  onPending: (text: string) => void;
  onChange: (items: string[]) => void;
}) {
  const text = pending;
  const full = items.length >= max;

  function add() {
    const next = text.trim();
    if (!next || full) return;
    onChange([...items, next]);
    onPending("");
  }

  return (
    <div className="brief__group">
      {heading && <h3 className="brief__group-title">{heading}</h3>}
      <div className="brief__row">
      {items.length > 0 && (
        <ul className="brief__chips" aria-label={title}>
          {items.map((item, index) => (
            <li key={`${index}-${item}`} className="brief__chip">
              <InlineText
                value={item}
                label={`${itemName} ${index + 1}`}
                maxLength={ITEM_MAX}
                editable={editable}
                onCommit={(next) => onChange(items.map((old, at) => (at === index ? next : old)))}
              />
              {editable && (
                <button
                  type="button"
                  className="brief__remove"
                  aria-label={`Remove ${item}`}
                  onClick={() => onChange(items.filter((_, at) => at !== index))}
                >
                  <svg viewBox="0 0 12 12" aria-hidden="true">
                    <path d="M3 3l6 6M9 3l-6 6" />
                  </svg>
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {editable &&
        (full ? (
          <p className="brief__note">That is the most it can hold: {max}.</p>
        ) : (
          <div className="brief__add">
            <input
              className="input brief__add-input"
              aria-label={addLabel}
              placeholder={placeholder}
              value={text}
              maxLength={ITEM_MAX}
              onChange={(event) => onPending(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  add();
                }
              }}
            />
            {/* Enter adds too; the button is for touch, and only once there is text. */}
            {text.trim() && (
              <button type="button" className="button button--small" onClick={add}>
                Add
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

/**
 * The idea brief as what the video must show: a subject line, the things it must show and
 * the things to keep out, each editable until the plan is approved. Saving sends the whole
 * brief with ids m1.. and a1.. in order; the backend remakes the prompts and the price.
 */
export function BriefChecklist({ brief, editable, onSave }: BriefChecklistProps) {
  const headingId = useId();
  const [subject, setSubject] = useState(brief.subject);
  const [mustShow, setMustShow] = useState(brief.must_show.map((item) => item.text));
  const [avoid, setAvoid] = useState(brief.avoid.map((item) => item.text));
  const [pendingMust, setPendingMust] = useState("");
  const [pendingAvoid, setPendingAvoid] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sending = useRef(false);

  // Text typed in an Add field counts as added: Save must not drop what the person can see.
  const withPending = (items: string[], pending: string, max: number) =>
    pending.trim() !== "" && items.length < max ? [...items, pending.trim()] : items;
  const allMust = withPending(mustShow, pendingMust, MUST_SHOW_MAX);
  const allAvoid = withPending(avoid, pendingAvoid, AVOID_MAX);

  const unchanged =
    subject === brief.subject && same(allMust, brief.must_show) && same(allAvoid, brief.avoid);
  const noMustShow = allMust.length === 0;
  const canSave = editable && !unchanged && !noMustShow && subject.trim() !== "" && !saving;

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!canSave || sending.current) return;
    sending.current = true;
    setSaving(true);
    setError(null);
    const next: Brief = {
      ...brief,
      subject: subject.trim(),
      must_show: allMust.map((text, index) => ({ id: `m${index + 1}` as MustShow["id"], text })),
      avoid: allAvoid.map((text, index) => ({ id: `a${index + 1}` as AvoidItem["id"], text })),
    };
    try {
      await onSave(next);
      setMustShow(allMust);
      setAvoid(allAvoid);
      setPendingMust("");
      setPendingAvoid("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The brief was not saved.");
    } finally {
      sending.current = false;
      setSaving(false);
    }
  }

  return (
    <form className="brief" aria-labelledby={headingId} onSubmit={save}>
      <p className="brief__subject">
        <InlineText
          value={subject}
          label="Video subject"
          maxLength={SUBJECT_MAX}
          editable={editable}
          onCommit={setSubject}
          className="brief__subject-text"
        />
      </p>
      <h2 id={headingId} className="brief__title">
        Must show
      </h2>

      <ChipList
        title="Must show"
        itemName="Must show item"
        items={mustShow}
        max={MUST_SHOW_MAX}
        editable={editable}
        addLabel="Add something it must show"
        placeholder="Add"
        pending={pendingMust}
        onPending={setPendingMust}
        onChange={setMustShow}
      />
      {editable && noMustShow && (
        <p className="field__error" id="brief-needs-one">
          Add at least one thing the video must show.
        </p>
      )}
      <ChipList
        title="Keep out"
        heading="Keep out"
        itemName="Avoid item"
        items={avoid}
        max={AVOID_MAX}
        editable={editable}
        addLabel="Add something to avoid"
        placeholder="Add"
        pending={pendingAvoid}
        onPending={setPendingAvoid}
        onChange={setAvoid}
      />

      {/* Nothing to save, nothing to press: the row appears with the first edit. */}
      {editable && !unchanged && (
        <div className="brief__actions">
          <button
            type="submit"
            className="button"
            disabled={!canSave}
            aria-busy={saving}
            aria-describedby={noMustShow ? "brief-needs-one" : undefined}
          >
            {saving ? "Saving…" : "Save brief"}
          </button>
          <p className="visually-hidden">Free. Re-prices the plan.</p>
        </div>
      )}
      {error && (
        <p className="screen__error" role="alert">
          {error} Your edits are still here.
        </p>
      )}
    </form>
  );
}

function same(texts: string[], items: { text: string }[]): boolean {
  return texts.length === items.length && texts.every((text, index) => text === items[index].text);
}
