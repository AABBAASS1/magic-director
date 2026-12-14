import { useRef, useState } from "react";
import type { RunOut } from "../api/types";
import { anchorCredits, firstRenderCost, firstRenderWords, makingFirstFrame } from "../lib/anchor";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./AnchorCard.css";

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
        <div className="anchorcard__frame anchorcard__frame--making" role="status">
          <span className="anchorcard__making">Making the first frame…</span>
        </div>
        <div className="anchorcard__side">
          <p className="anchorcard__lead">
            One image sets the look every clip starts from. No clip is made until you have seen it.
          </p>
        </div>
      </div>
    );
  }

  const forecast = run.forecast;
  const next = forecast ? firstRenderCost(forecast) : null;
  const regenerate = anchorCredits(forecast);

  return (
    <div className="anchorcard">
      <figure className="anchorcard__frame">
        <img className="anchorcard__image" src={run.anchor_url} alt="First frame for your video" />
      </figure>
      <div className="anchorcard__side">
        <p className="anchorcard__lead">
          Every clip starts from this frame, so the look stays the same. Check it before credits go
          into clips.
        </p>
        <div className="anchorcard__go">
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
                {next !== null && <span className="anchorcard__price num">{formatCredits(next)}</span>}
              </>
            )}
          </button>
          {forecast && next !== null && (
            <p className="field__hint">
              Then it makes {firstRenderWords(forecast)}.
            </p>
          )}
        </div>
        {run.anchor_can_regenerate ? (
          <div className="anchorcard__again">
            <button
              type="button"
              className="button button--reroll"
              aria-busy={busy === "regenerate"}
              disabled={busy !== null}
              onClick={() => void act("regenerate")}
            >
              {busy === "regenerate" ? "Making a new one…" : `Make a new one (${formatCredits(regenerate)} credits)`}
            </button>
            <p className="field__hint">You can do this once.</p>
          </div>
        ) : (
          run.anchor_source === "generated" && (
            <p className="field__hint">You already used your one new image.</p>
          )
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
