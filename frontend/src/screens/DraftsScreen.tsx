import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { approveShot, finalizeRun, rejectShot } from "../api/client";
import type { Forecast, RunOut, RunStatus, ShotForecast, ShotOut, ShotStatus } from "../api/types";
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

/** The pill colour of each status: green approved, red failed, blue in progress. */
const SHOT_STATUS_PILL: Record<ShotStatus, string> = {
  PENDING: "pill",
  DRAFTING: "pill pill--blue",
  DRAFT_READY: "pill pill--blue",
  APPROVED: "pill pill--green",
  REJECTED: "pill pill--purple",
  FINALIZING: "pill pill--blue",
  FINAL_READY: "pill pill--green",
  FAILED: "pill pill--red",
};

/** Statuses in which a shot is being (or about to be) rendered: its frame shows motion. */
const RENDERING: ReadonlySet<ShotStatus> = new Set(["DRAFTING", "REJECTED", "FINALIZING"]);

/** Ids that let the screen move focus after an approval (critique F10). */
const approveButtonId = (index: number) => `approve-shot-${index}`;
const FINALIZE_BUTTON_ID = "finalize-button";

/**
 * Step 3: review each shot's render, approve it or regenerate it, then render full quality.
 *
 * A drafted shot shows its cheap draft; a shot that skipped the draft shows its
 * full-quality render. Shot actions wait while the run is rendering (the backend guards
 * this too), and full quality waits until every shot is approved.
 */
export function DraftsScreen() {
  const { run } = useRunContext();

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

  return <DraftsReview run={run} forecast={run.forecast} />;
}

/** The review itself, once the run has a forecast and has been approved. */
function DraftsReview({ run, forecast }: { run: RunOut; forecast: Forecast }) {
  const { refresh } = useRunContext();
  const navigate = useNavigate();
  const prices = new Map<number, ShotForecast>(forecast.shots.map((shot) => [shot.index, shot]));
  const reviewable = run.status === "DRAFTS_READY";
  // Shot actions exist only while drafts are under review; after that they would be dead.
  const reviewing = run.status === "DRAFTING" || run.status === "DRAFTS_READY";

  // After an approval the pressed button is disabled and would drop focus to the page.
  // Once the run shows that approval, focus moves to the next shot to review, or to the
  // Render button when none is left, and the change is announced. Both are DOM work, so
  // the pending approval and the live region are refs rather than state.
  const justApproved = useRef<number | null>(null);
  const announcer = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    const index = justApproved.current;
    if (index === null) return;
    const shot = run.shots.find((candidate) => candidate.index === index);
    if (shot?.status !== "APPROVED") return;
    justApproved.current = null;
    const approved = run.shots.filter((candidate) => candidate.status === "APPROVED").length;
    const after = run.shots.filter((candidate) => candidate.index > index);
    const before = run.shots.filter((candidate) => candidate.index < index);
    const next = [...after, ...before].find((candidate) => candidate.status === "DRAFT_READY");
    document.getElementById(next ? approveButtonId(next.index) : FINALIZE_BUTTON_ID)?.focus();
    if (announcer.current) {
      announcer.current.textContent = `Shot ${index + 1} approved. ${approved} of ${run.shots.length} shots approved.`;
    }
  }, [run]);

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
        <section className="card drafts__failed" aria-labelledby="run-failed-title">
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
      <p ref={announcer} className="visually-hidden" role="status" aria-live="polite" />

      <ol className="takes" aria-label="Shots">
        {run.shots.map((shot) => (
          <li key={shot.id} className="takes__item">
            <ShotCard
              runId={run.id}
              runStatus={run.status}
              shot={shot}
              price={prices.get(shot.index)}
              showActions={reviewing}
              actionsEnabled={reviewable}
              onChanged={refresh}
              onApproved={() => {
                justApproved.current = shot.index;
              }}
            />
          </li>
        ))}
      </ol>
    </div>
  );
}

// ---- the decision: render full quality ------------------------------------------------

/**
 * The run's next step, priced from the backend's forecast (finalize_cost). Before every
 * shot is approved it says how many are left; once full quality has started, or the run
 * has ended, it says so and points to Final instead of leaving dead priced buttons.
 */
function FinalizeBar({ run, forecast }: { run: RunOut; forecast: Forecast }) {
  const { refresh } = useRunContext();
  const navigate = useNavigate();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  const finalPath = `/runs/${run.id}/final`;
  const total = run.shots.length;
  const approved = run.shots.filter((shot) => shot.status === "APPROVED").length;
  const ready = run.shots.filter((shot) => shot.status === "DRAFT_READY").length;
  const unapproved = run.shots.filter((shot) => shot.status !== "APPROVED");
  const allApproved = total > 0 && approved === total;
  const reviewable = run.status === "DRAFTS_READY";
  const canFinalize = reviewable && allApproved && !sending;
  // "Approve the remaining N": only when every shot left is a render waiting for review.
  const canApproveRest =
    reviewable &&
    !sending &&
    unapproved.length > 0 &&
    unapproved.every((shot) => shot.status === "DRAFT_READY");
  const cost = formatCredits(forecast.finalize_cost);

  // The run ended (failed) or stopped at the cap: the notice above says why and what next.
  if (run.status === "FAILED" || run.status === "PAUSED_BUDGET") return null;
  if (run.status === "FINALIZING" || run.status === "FINAL_READY") {
    return (
      <p className="card finalize__moved">
        {run.status === "FINALIZING"
          ? "Every shot is approved and full quality is rendering. "
          : "Full quality is done and the final video is ready. "}
        <Link to={finalPath}>Go to Final</Link>
      </p>
    );
  }

  /** Approve each shot still waiting (one explicit press), then start full quality. */
  async function startFullQuality(approveFirst: ShotOut[]) {
    if (sent.current) return;
    sent.current = true;
    setSending(true);
    setError(null);
    try {
      for (const shot of approveFirst) await approveShot(run.id, shot.id);
    } catch (caught) {
      setError(`Not every shot was approved. ${sentence(errorText(caught))}`);
      await refresh();
      setSending(false);
      sent.current = false;
      return;
    }
    try {
      await finalizeRun(run.id);
      await refresh();
      navigate(finalPath);
    } catch (caught) {
      setError(`Full quality did not start. ${sentence(errorText(caught))}`);
      if (approveFirst.length > 0) await refresh();
      setSending(false);
      sent.current = false;
    }
  }

  let progress: string;
  if (run.status === "DRAFTING") {
    progress = `Rendering drafts: ${ready + approved} of ${total} shots ready`;
  } else if (allApproved) {
    progress = "Every shot is approved";
  } else {
    progress = `${approved} of ${total} shots approved`;
  }

  return (
    <section className="card finalize" aria-label="Full quality">
      <div className="finalize__actions">
        {/* One primary at a time (critique F3): while shots wait, approving them is the
            next step; the render button appears once every shot is approved. */}
        {canApproveRest ? (
          <button
            type="button"
            className="button button--primary"
            aria-busy={sending}
            aria-label={
              sending
                ? undefined
                : `Approve the remaining ${unapproved.length} and render full quality, ${cost} credits`
            }
            aria-describedby="finalize-progress"
            onClick={() => void startFullQuality(unapproved)}
          >
            {sending ? (
              "Starting full quality…"
            ) : (
              <>
                Approve the remaining {unapproved.length} and render full quality
                <span className="finalize__price num">{cost}</span>
              </>
            )}
          </button>
        ) : (
          <button
            id={FINALIZE_BUTTON_ID}
            type="button"
            className="button button--primary"
            disabled={!canFinalize}
            aria-busy={sending}
            aria-label={`Render full quality, ${cost} credits`}
            aria-describedby="finalize-progress"
            onClick={() => void startFullQuality([])}
          >
            {sending ? (
              "Starting full quality…"
            ) : (
              <>
                Render full quality
                <span className="finalize__price num">{cost}</span>
              </>
            )}
          </button>
        )}
      </div>
      <p
        className="field__hint finalize__progress"
        id="finalize-progress"
        aria-live={run.status === "DRAFTING" ? "polite" : "off"}
      >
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

/** A drafted shot's full-quality line, in the tense it is in (critique F19). */
function fullQualityLabel(runStatus: RunStatus, shotStatus: ShotStatus): string {
  if (shotStatus === "FINAL_READY") return "Full quality rendered:";
  if (runStatus === "FINALIZING") return "Full quality rendering:";
  if (runStatus === "FAILED" || runStatus === "FINAL_READY") return "Full quality not rendered:";
  return "Full quality next";
}

function ShotCard({
  runId,
  runStatus,
  shot,
  price,
  showActions,
  actionsEnabled,
  onChanged,
  onApproved,
}: {
  runId: string;
  runStatus: RunStatus;
  shot: ShotOut;
  price: ShotForecast | undefined;
  /** False once review is over (or paused): then the card is read-only. */
  showActions: boolean;
  actionsEnabled: boolean;
  onChanged: () => Promise<void>;
  onApproved: () => void;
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
  // A ready shot during a draft render: say why its buttons wait (critique F9).
  const waitsForOthers = runStatus === "DRAFTING" && shot.status === "DRAFT_READY";

  async function act(action: "approve" | "regenerate") {
    if (sent.current) return;
    sent.current = true;
    setBusy(true);
    setError(null);
    try {
      if (action === "approve") {
        await approveShot(runId, shot.id);
        onApproved();
      } else {
        await rejectShot(runId, shot.id);
      }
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
    <article className="card take" aria-labelledby={titleId}>
      <header className="take__head">
        <h2 id={titleId} className="take__title">
          Shot {number}
        </h2>
        {/* "Ready for review" would repeat on every card; the Approve button says it. */}
        <p
          className={`take__status ${SHOT_STATUS_PILL[shot.status]}${shot.status === "DRAFT_READY" ? " visually-hidden" : ""}`}
        >
          {SHOT_STATUS_TEXT[shot.status]}
        </p>
      </header>

      <p className="take__kind">
        <span className={`dot dot--${drafted ? "drafts" : "full-quality"}`} aria-hidden="true" />
        {drafted ? "Draft" : "Full quality, draft skipped"}
      </p>

      <div
        className={`take__frame${shot.draft_url ? "" : " take__frame--empty"}${RENDERING.has(shot.status) ? ` take__frame--rendering take__frame--${drafted ? "drafts" : "full-quality"}` : ""}`}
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
          <span className="take__empty">
            {shot.status === "FAILED" ? "No video" : "No video yet"}
          </span>
        )}
      </div>

      <p className="take__description">{shot.description}</p>
      <p className="take__meta">
        <span>
          {drafted ? "Drafts rendered" : "Full-quality renders"}{" "}
          <span className="num take__value">{shot.draft_attempts}</span>
        </span>
      </p>
      {drafted && price && (
        <p className="take__next">
          <span className="dot dot--full-quality" aria-hidden="true" />
          {fullQualityLabel(runStatus, shot.status)} <span className="num">{formatCredits(price.final)}</span>
        </p>
      )}

      {shot.status === "FAILED" && (
        <p className="take__failed">
          This render failed. Regenerate to try again.
        </p>
      )}
      {showActions && waitsForOthers && (
        <p className="take__hint">
          Review opens once every shot has finished rendering.
        </p>
      )}

      {showActions && (
        <div className="take__actions">
          <button
            id={approveButtonId(shot.index)}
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
            className="button button--reroll"
            disabled={!canRegenerate}
            aria-label={regenerateLabel}
            onClick={() => void act("regenerate")}
          >
            Regenerate
            {regenerateCost !== null && (
              <span className="take__price num">{formatCredits(regenerateCost)}</span>
            )}
          </button>
        </div>
      )}

      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
    </article>
  );
}
