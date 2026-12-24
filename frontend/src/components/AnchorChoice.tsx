import { useId, useState } from "react";
import { checkAnchorFile } from "../lib/anchorFile";
import "./AnchorChoice.css";

/**
 * The first frame every shot starts from. The default is generated (its 5 credits are in
 * the forecast); a quiet option swaps in the user's own photo for free.
 */
export function AnchorChoice({
  onUpload,
  uploaded = false,
  credits,
}: {
  onUpload: (file: File) => Promise<void>;
  /** True when the run already uses an uploaded photo. */
  uploaded?: boolean;
  /** The forecast's price for the generated image; 5 when the run has no forecast of it. */
  credits?: number;
}) {
  const inputId = useId();
  const hintId = useId();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function pick(file: File | undefined, input: HTMLInputElement) {
    if (!file) return;
    const refused = checkAnchorFile(file);
    if (refused) {
      setError(refused);
      input.value = "";
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await onUpload(file);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The photo was not uploaded.");
    } finally {
      setBusy(false);
      input.value = "";
    }
  }

  return (
    <div className="anchor">
      {uploaded && <p className="anchor__text">Starts from your photo</p>}
      <label className="anchor__pick" htmlFor={inputId} aria-busy={busy}>
        <input
          id={inputId}
          className="anchor__input"
          type="file"
          accept="image/png,image/jpeg"
          aria-describedby={uploaded ? undefined : hintId}
          disabled={busy}
          onChange={(event) => void pick(event.target.files?.[0], event.target)}
        />
        <span className="anchor__label">
          {busy ? "Uploading…" : uploaded ? "Use another photo" : "Start from my own photo"}
        </span>
      </label>
      {/* The price it replaces, for screen readers; on screen the total says it once it changes. */}
      {!uploaded && (
        <span id={hintId} className="visually-hidden">
          Free, instead of a generated first frame for {credits ?? 5} credits.
        </span>
      )}
      {error && (
        <p className="field__error anchor__error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
