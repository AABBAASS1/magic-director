import { useRef, useState } from "react";
import type { RunOut, ShotOut } from "../api/types";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./PreviewBoard.css";
import "./ShotFrame.css";

/**
 * A picture of every shot, in order, before any video is bought. Each clip starts from its
 * picture, so this is what gets animated. While they are being made they land one by one.
 */
export function PreviewBoard({
  run,
  onRedo,
}: {
  run: RunOut;
  onRedo: (shot: ShotOut) => Promise<void>;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);
  const ready = run.status === "PREVIEWS_READY";
  // They are made one after another: the light is on the one being made now.
  const making = ready ? -1 : run.shots.findIndex((shot) => !shot.still_url);

  async function redo(shot: ShotOut) {
    if (sent.current) return;
    sent.current = true;
    setBusy(shot.id);
    setError(null);
    try {
      await onRedo(shot);
    } catch (caught) {
      setError(`No new picture. ${sentence(errorText(caught))}`);
    } finally {
      sent.current = false;
      setBusy(null);
    }
  }

  return (
    <div className="node previews" data-node="previews">
      <ol className="previews__list" aria-label="Shots">
        {run.shots.map((shot, position) => {
          const number = shot.index + 1;
          return (
            <li key={shot.id} className="previews__shot">
              <div className={`frame${shot.still_url || ready ? "" : " frame--empty"}${position === making ? " frame--rendering" : ""}`}>
                {shot.still_url ? (
                  <img className="frame__video" src={shot.still_url} alt={`Shot ${number}: ${shot.description}`} />
                ) : (
                  ready && <p className="frame__words">No picture. This shot starts from your photo.</p>
                )}
                <span className="previews__number num" aria-hidden="true">
                  {number}
                </span>
              </div>
              {ready && (
                <button
                  type="button"
                  className="button button--small button--quiet"
                  disabled={busy !== null}
                  aria-busy={busy === shot.id}
                  aria-label={`Redo picture ${number}, ${formatCredits(run.still_price)} credits`}
                  onClick={() => void redo(shot)}
                >
                  Redo <span className="price num">{formatCredits(run.still_price)}</span>
                </button>
              )}
            </li>
          );
        })}
      </ol>
      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
