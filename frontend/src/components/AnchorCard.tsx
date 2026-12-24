import { useRef, useState } from "react";
import type { RunOut } from "../api/types";
import { anchorCredits, firstRenderCost, makingFirstFrame } from "../lib/anchor";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./AnchorCard.css";
import "./ShotFrame.css";

/**
 * The checkpoint before any credits go into clips. The first frame is the only thing made
 * after Approve; here the user sees it large and either goes on (the clips are bought now,
 * and the price is on the button) or makes one new image, once.
 */
export function AnchorCard({
  run,
  onAccept,
  onRegenerate,
}: {
  run: RunOut;
  onAccept: () => Promise<void>;
  onRegenerate: () => Promise<void>;
}) {
  const [busy, setBusy] = useState<"accept" | "regenerate" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  async function act(kind: "accept" | "regenerate") {
    if (sent.current) return;
    sent.current = true;
    setBusy(kind);
    setError(null);
    try {
      await (kind === "accept" ? onAccept() : onRegenerate());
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
    return (
      <div className="anchorcard">
        <div className="anchorcard__frame frame frame--empty frame--rendering" role="status">
          <span className="visually-hidden">Making the first frame…</span>
        </div>
      </div>
    );
  }

  const forecast = run.forecast;
  const next = forecast ? firstRenderCost(forecast) : null;
  const regenerate = anchorCredits(forecast);

  return (
    <div className="anchorcard">
      <figure className="anchorcard__frame frame">
        <img className="anchorcard__image" src={run.anchor_url} alt="First frame for your video" />
      </figure>
      <div className="anchorcard__side">
          <button
            id="anchor-accept"
            type="button"
            className="button button--primary"
            aria-busy={busy === "accept"}
            disabled={busy !== null}
            aria-label={next === null ? "Use this image" : `Use this image, ${formatCredits(next)} credits`}
            onClick={() => void act("accept")}
          >
            {busy === "accept" ? (
              "Starting…"
            ) : (
              <>
                Use this image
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
            aria-label={busy === "regenerate" ? undefined : `Make a new one, ${formatCredits(regenerate)} credits`}
            disabled={busy !== null}
            onClick={() => void act("regenerate")}
          >
            {busy === "regenerate" ? (
              "Making a new one…"
            ) : (
              <>
                Make a new one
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
