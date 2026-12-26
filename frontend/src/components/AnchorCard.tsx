import { useRef, useState } from "react";
import type { RunOut } from "../api/types";
import { afterLookCost, makingFirstFrame } from "../lib/anchor";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./AnchorCard.css";
import "./ShotFrame.css";

/**
 * The first checkpoint. Only photos of the main shot are made after Approve; here the user
 * picks the one every shot is built from and goes on (the price of what comes next is on the
 * button), or makes one more, once. Older plans have a single photo and nothing to pick.
 */
export function AnchorCard({
  run,
  onAccept,
  onRegenerate,
}: {
  run: RunOut;
  onAccept: (takeId?: string) => Promise<void>;
  onRegenerate: () => Promise<void>;
}) {
  const [busy, setBusy] = useState<"accept" | "regenerate" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const sent = useRef(false);
  const several = run.takes.length > 1;
  // Until the user picks, the one the backend has chosen.
  const chosen = picked ?? run.takes.find((take) => take.url === run.anchor_url)?.id;

  async function act(kind: "accept" | "regenerate") {
    if (sent.current) return;
    sent.current = true;
    setBusy(kind);
    setError(null);
    try {
      await (kind === "accept" ? onAccept(several ? chosen : undefined) : onRegenerate());
    } catch (caught) {
      setError(
        `${kind === "accept" ? "Not accepted." : "No new image."} ${sentence(errorText(caught))}`,
      );
    } finally {
      sent.current = false;
      setBusy(null);
    }
  }

  if (makingFirstFrame(run) || !run.anchor_url) {
    const total = run.progress?.total ?? run.forecast?.takes ?? 1;
    if (total > 1) {
      return (
        <div className="node anchorcard anchorcard--several" data-node="first-frame">
          <div className="anchorcard__takes" role="status" aria-label="Photos so far">
            {Array.from({ length: total }, (_, index) => {
              const take = run.takes[index];
              return (
                <div key={index} className={`frame${take ? "" : " frame--empty"}${index === run.takes.length ? " frame--rendering" : ""}`}>
                  {take && <img className="anchorcard__image" src={take.url} alt={`Photo ${index + 1}`} />}
                </div>
              );
            })}
          </div>
        </div>
      );
    }
    return (
      <div className="node anchorcard" data-node="first-frame">
        <div className="frame frame--empty frame--rendering" role="status">
          <span className="visually-hidden">Making the first frame…</span>
        </div>
      </div>
    );
  }

  const forecast = run.forecast;
  const next = forecast ? afterLookCost(forecast) : null;
  const regenerate = run.take_price;
  const use = several ? "Use this photo" : "Use this image";
  const another = several ? "Make another" : "Make a new one";

  return (
    <div className={`node anchorcard${several ? " anchorcard--several" : ""}`} data-node="first-frame">
      {several ? (
        <fieldset className="anchorcard__takes" disabled={busy !== null}>
          <legend className="visually-hidden">Photos to build your video from</legend>
          {run.takes.map((take, index) => (
            <label key={take.id} className="frame anchorcard__take">
              <input
                type="radio"
                name="take"
                className="anchorcard__radio"
                checked={take.id === chosen}
                onChange={() => setPicked(take.id)}
              />
              <img className="anchorcard__image" src={take.url} alt={`Photo ${index + 1}`} />
            </label>
          ))}
        </fieldset>
      ) : (
        <figure className="frame">
          <img className="anchorcard__image" src={run.anchor_url} alt="First frame for your video" />
        </figure>
      )}
      <div className="anchorcard__side">
        <button
          id="anchor-accept"
          type="button"
          className="button button--primary"
          aria-busy={busy === "accept"}
          disabled={busy !== null}
          aria-label={next === null ? use : `${use}, ${formatCredits(next)} credits`}
          onClick={() => void act("accept")}
        >
          {busy === "accept" ? (
            "Starting…"
          ) : (
            <>
              {use}
              {next !== null && (
                <span className="price num">{formatCredits(next)}</span>
              )}
            </>
          )}
        </button>
        {/* One new image is allowed; once it is used the option simply goes. */}
        {run.anchor_can_regenerate && (
          <button
            type="button"
            className="button"
            aria-busy={busy === "regenerate"}
            aria-label={busy === "regenerate" ? undefined : `${another}, ${formatCredits(regenerate)} credits`}
            disabled={busy !== null}
            onClick={() => void act("regenerate")}
          >
            {busy === "regenerate" ? (
              "Starting…"
            ) : (
              <>
                {another}
                <span className="price num">{formatCredits(regenerate)}</span>
              </>
            )}
          </button>
        )}
        {error && (
          <p className="field__error" role="alert">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
