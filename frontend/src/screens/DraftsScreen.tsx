import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { approveShot, finalizeRun, rejectShot } from "../api/client";
import type { Forecast, RunOut, ShotForecast, ShotOut, ShotStatus } from "../api/types";
import { PauseNotice } from "../components/PauseNotice";
import { useRunContext } from "../layout/runContext";
import { errorText, sentence } from "../lib/errors";
import { formatCredits } from "../lib/format";
import "./DraftsScreen.css";

/** What each shot status means to the person reviewing it. */
const SHOT_STATUS_TEXT: Record<ShotStatus, string> = {
  PENDING: "Waiting to render",
  DRAFTING: "Rendering…",
  DRAFT_READY: "Ready for review",
  APPROVED: "Approved",
  REJECTED: "Queued to render again",
  FINALIZING: "Rendering full quality…",
  FINAL_READY: "Full quality ready",
  FAILED: "Failed",
};

/** Statuses in which a shot is being (or about to be) rendered: its frame shows motion. */
const RENDERING: ReadonlySet<ShotStatus> = new Set(["DRAFTING", "REJECTED", "FINALIZING"]);

/**
 * What "Render full quality" will cost: the full-quality price of each drafted shot.
 * Shots that skipped the draft were already rendered at full quality, and that render is
 * reused. The prices come from the backend's forecast; this only adds them up.
 */
function fullQualityCost(forecast: Forecast): number {
  return forecast.shots
    .filter((shot) => shot.policy === "draft")
    .reduce((sum, shot) => sum + shot.final, 0);
}

/**
 * Step 3: review each shot's render, approve it or regenerate it, then render full quality.
 *
 * A drafted shot shows its cheap draft; a shot that skipped the draft shows its
 * full-quality render. Shot actions wait while the run is rendering (the backend guards
 * this too), and full quality waits until every shot is approved.
 */
export function DraftsScreen() {
  const { run, refresh } = useRunContext();
  const navigate = useNavigate();

  if (run.status === "PLANNED" || run.status === "COMING_SOON" || !run.forecast) {
    return (
      <div className="screen">
        <h1 className="screen__title">Drafts</h1>
        <p>
          Nothing has been rendered for this run yet: its plan is waiting for approval.{" "}
          <Link to={`/runs/${run.id}/plan`}>Go to the plan</Link>
        </p>
      </div>
    );
  }

  const forecast = run.forecast;
  const prices = new Map<number, ShotForecast>(forecast.shots.map((shot) => [shot.index, shot]));
  const reviewable = run.status === "DRAFTS_READY";

  /** After a raise, go where the run resumed: full quality lives on the Final step. */
  async function resumed(next: RunOut) {
    await refresh();
    if (next.status === "FINALIZING") navigate(`/runs/${run.id}/final`);
  }

  return (
    <div className="screen screen--wide drafts">
      <header className="drafts__header">
        <h1 className="screen__title">Drafts</h1>
        <p className="screen__lead drafts__idea">{run.idea}</p>
      </header>

      {run.status === "PAUSED_BUDGET" && <PauseNotice run={run} onResumed={resumed} />}
      {run.status === "FAILED" && (
        <section className="drafts__failed" aria-labelledby="run-failed-title">
          <h2 id="run-failed-title" className="drafts__failed-title">
            This run failed
          </h2>
          <p>
            It stopped before the final video was made, and nothing more will be spent on it.{" "}
            <Link to="/">Start a new run</Link>
          </p>
        </section>
      )}

      <FinalizeBar run={run} forecast={forecast} />

      <ol className="takes" aria-label="Shots">
        {run.shots.map((shot) => (
          <li key={shot.id} className="takes__item">
            <ShotCard
              runId={run.id}
              shot={shot}
              price={prices.get(shot.index)}
              actionsEnabled={reviewable}
              onChanged={refresh}
            />
          </li>
        ))}
      </ol>
    </div>
  );
}

// ---- the decision: render full quality ------------------------------------------------

function FinalizeBar({ run, forecast }: { run: RunOut; forecast: Forecast }) {
  const { refresh } = useRunContext();
  const navigate = useNavigate();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  const total = run.shots.length;
  const approved = run.shots.filter((shot) => shot.status === "APPROVED").length;
  const ready = run.shots.filter((shot) => shot.status === "DRAFT_READY").length;
  const allApproved = total > 0 && approved === total;
  const canFinalize = run.status === "DRAFTS_READY" && allApproved && !sending;
  const cost = fullQualityCost(forecast);

  if (run.status === "FINALIZING" || run.status === "FINAL_READY") {
    return (
      <p className="finalize__moved">
        Every shot was approved and full quality has started.{" "}
        <Link to={`/runs/${run.id}/final`}>Go to Final</Link>
      </p>
    );
  }

  async function finalize() {
    if (!canFinalize || sent.current) return;
    sent.current = true;
    setSending(true);
    setError(null);
    try {
      await finalizeRun(run.id);
      await refresh();
      navigate(`/runs/${run.id}/final`);
    } catch (caught) {
      setError(`Full quality did not start. ${sentence(errorText(caught))}`);
      setSending(false);
      sent.current = false;
    }
  }

  let progress: string;
  if (run.status === "DRAFTING") {
    progress = `Rendering drafts: ${ready + approved} of ${total} shots ready.`;
  } else if (allApproved) {
    progress = "Every shot is approved. Drafted shots render again at full quality; the others are reused as they are.";
  } else {
    progress = `${approved} of ${total} shots approved. Approve every shot to render full quality.`;
  }

  return (
    <section className="finalize" aria-label="Full quality">
      <button
        type="button"
        className="button button--primary"
        disabled={!canFinalize}
        aria-busy={sending}
        aria-describedby="finalize-progress"
        onClick={() => void finalize()}
      >
        {sending ? "Starting full quality…" : `Render full quality, ${formatCredits(cost)} credits`}
      </button>
      <p className="field__hint finalize__progress" id="finalize-progress">
        {progress}
      </p>
      {error && (
        <p className="screen__error finalize__error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}

// ---- one shot ------------------------------------------------------------------------

function ShotCard({
  runId,
  shot,
  price,
  actionsEnabled,
  onChanged,
}: {
  runId: string;
  shot: ShotOut;
  price: ShotForecast | undefined;
  actionsEnabled: boolean;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  const number = shot.index + 1;
  const drafted = shot.policy === "draft";
  // A regenerate re-renders whatever this shot shows for review: its draft, or its
  // full-quality render when the draft was skipped. The price is the forecast's.
  const regenerateCost = price ? (drafted ? price.draft : price.final) : null;
  const titleId = `shot-${shot.index}-title`;

  const canApprove = actionsEnabled && !busy && shot.status === "DRAFT_READY";
  const canRegenerate =
    actionsEnabled && !busy && (shot.status === "DRAFT_READY" || shot.status === "FAILED");
  const isApproved = shot.status === "APPROVED";

  async function act(action: "approve" | "regenerate") {
    if (sent.current) return;
    sent.current = true;
    setBusy(true);
    setError(null);
    try {
      if (action === "approve") await approveShot(runId, shot.id);
      else await rejectShot(runId, shot.id);
      await onChanged();
    } catch (caught) {
      const what = action === "approve" ? "Not approved." : "Not regenerated.";
      setError(`${what} ${sentence(errorText(caught))}`);
    } finally {
      sent.current = false;
      setBusy(false);
    }
  }

  const regenerateLabel =
    regenerateCost === null
      ? `Regenerate shot ${number}`
      : `Regenerate shot ${number}, ${formatCredits(regenerateCost)} credits`;

  return (
    <article className="take" aria-labelledby={titleId}>
      <header className="take__head">
        <h2 id={titleId} className="take__title">
          Shot {number}
        </h2>
        <p className={`take__status take__status--${shot.status.toLowerCase()}`}>
          {SHOT_STATUS_TEXT[shot.status]}
        </p>
      </header>

      <p className="take__kind">
        <span className={`swatch swatch--${drafted ? "drafts" : "full-quality"}`} />
        {drafted ? "Draft" : "Full quality, draft skipped"}
      </p>

      <div
        className={`take__frame${RENDERING.has(shot.status) ? ` take__frame--rendering take__frame--${drafted ? "drafts" : "full-quality"}` : ""}`}
      >
        {shot.draft_url ? (
          <video
            className="take__video"
            src={shot.draft_url}
            aria-label={`Shot ${number} ${drafted ? "draft" : "full-quality render"}`}
            controls
            muted
            playsInline
            preload="metadata"
          />
        ) : (
          <span className="take__empty">{shot.status === "FAILED" ? "No video" : "No video yet"}</span>
        )}
      </div>

      <p className="take__description">{shot.description}</p>
      <p className="take__meta">
        <span>{shot.model}</span>
        <span>
          Attempts <span className="num">{shot.draft_attempts}</span>
        </span>
      </p>

      {shot.status === "FAILED" && (
        <p className="take__failed">
          This render failed, so there is nothing to review. Regenerate to try it again.
        </p>
      )}

      <div className="take__actions">
        <button
          type="button"
          className="button"
          disabled={!canApprove}
          aria-label={isApproved ? `Shot ${number} approved` : `Approve shot ${number}`}
          onClick={() => void act("approve")}
        >
          {isApproved ? "Approved" : "Approve"}
        </button>
        <button
          type="button"
          className="button"
          disabled={!canRegenerate}
          aria-label={regenerateLabel}
          onClick={() => void act("regenerate")}
        >
          Regenerate
          {regenerateCost !== null && (
            <span className="take__price">
              <span className="swatch swatch--reroll" />
              <span className="num">{formatCredits(regenerateCost)}</span>
            </span>
          )}
        </button>
      </div>

      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
    </article>
  );
}
