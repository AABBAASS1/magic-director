import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ApiError,
  acceptAnchor,
  approveShot,
  cancelFeedback,
  confirmFeedback,
  finalizeRun,
  proposeFeedback,
  regenerateAnchor,
  rejectShot,
} from "../api/client";
import type { Brief, Forecast, PromptChangeOut, RunOut, RunStatus, ShotForecast, ShotOut, ShotStatus } from "../api/types";
import { AnchorCard } from "../components/AnchorCard";
import { FeedbackBox } from "../components/FeedbackBox";
import { OnBriefChips } from "../components/OnBriefChips";
import { PauseNotice } from "../components/PauseNotice";
import { ShotStrip } from "../components/ShotStrip";
import { useRunContext } from "../layout/runContext";
import { makingFirstFrame } from "../lib/anchor";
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
        <h1 className="screen__title">Review your drafts</h1>
        <p className="screen__lead">Nothing is made until the plan is approved.</p>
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

  /** Run an anchor call, then re-read the run; a 409 or 502 re-reads it too, then is shown. */
  async function anchorAction(call: () => Promise<unknown>) {
    try {
      await call();
    } catch (caught) {
      if (caught instanceof ApiError && (caught.status === 409 || caught.status === 502)) {
        await refresh();
      }
      throw caught;
    }
    await refresh();
  }

  // The checkpoint before any clip is bought: the first frame, then the user's OK.
  if (run.status === "ANCHOR_READY" || makingFirstFrame(run)) {
    return (
      <div className="screen drafts drafts--anchor">
        <header className="drafts__header">
          <h1 className="screen__title">
            {run.status === "ANCHOR_READY" ? "Check the first frame" : "Making your first frame"}
          </h1>
        </header>
        <AnchorCard
          run={run}
          onAccept={() => anchorAction(() => acceptAnchor(run.id))}
          onRegenerate={() => anchorAction(() => regenerateAnchor(run.id))}
        />
      </div>
    );
  }

  const flaggedCount = run.shots.filter(needsFix).length;
  // Flagged shots first, so the one that needs you is the first thing you see.
  const ordered = [...run.shots].sort(
    (a, b) => Number(needsFix(b)) - Number(needsFix(a)) || a.index - b.index,
  );

  return (
    <div className="screen drafts">
      <header className="drafts__header">
        <h1 className="screen__title">{draftsTitle(run.status, flaggedCount)}</h1>
        <p className="drafts__status">{draftsStatus(run)}</p>
      </header>

      <ShotStrip shots={run.shots} />

      {run.status === "PAUSED_BUDGET" && <PauseNotice run={run} onResumed={resumed} />}
      {run.status === "FAILED" && (
        <section className="drafts__failed" aria-labelledby="run-failed-title">
          <h2 id="run-failed-title" className="drafts__failed-title">
            This run failed
          </h2>
          <p>
            {run.failure_reason ?? "It stopped before the final video was made."} Nothing more
            will be spent on it.{" "}
            <Link to="/">Start a new run</Link>
          </p>
        </section>
      )}

      <FinalizeBar run={run} forecast={forecast} flagged={flaggedCount > 0} />
      <p ref={announcer} className="visually-hidden" role="status" aria-live="polite" />

      <ol className="takes" aria-label="Shots">
        {ordered.map((shot) => (
          <li key={shot.id} id={`shot-${shot.index}`} className="takes__item">
            <ShotCard
              runId={run.id}
              brief={run.brief}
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

/** A shot the on-brief check flagged that still waits for your decision. */
function needsFix(shot: ShotOut): boolean {
  return shot.check?.flagged === true && shot.status === "DRAFT_READY";
}

function draftsTitle(status: RunStatus, flagged: number): string {
  if (status === "DRAFTING") return "Making your drafts";
  if (status === "PAUSED_BUDGET") return "Raise the budget to go on";
  if (status === "FAILED") return "This run stopped";
  if (status === "FINALIZING" || status === "FINAL_READY") return "Your drafts";
  if (flagged === 1) return "One shot needs a fix";
  if (flagged > 1) return `${flagged} shots need a fix`;
  return "Review your drafts";
}

/** The one status line under the title: what is rendering, or how many are approved. */
function draftsStatus(run: RunOut): string {
  const total = run.shots.length;
  const count = (...statuses: ShotStatus[]) =>
    run.shots.filter((shot) => statuses.includes(shot.status)).length;
  if (run.status === "DRAFTING") {
    // Said once here, not on every card: review waits for the last render.
    return `${count("DRAFT_READY", "APPROVED")} of ${total} ready. Review opens when all are done.`;
  }
  if (run.status === "FINALIZING") return "All approved. Making the final video.";
  if (run.status === "FINAL_READY") return "All approved. The final video is ready.";
  return `${count("APPROVED")} of ${total} approved`;
}

// ---- the decision: render full quality ------------------------------------------------

/**
 * The run's next step, priced from the backend's forecast (finalize_cost). Before every
 * shot is approved it says how many are left; once full quality has started, or the run
 * has ended, it says so and points to Final instead of leaving dead priced buttons.
 */
function FinalizeBar({
  run,
  forecast,
  flagged,
}: {
  run: RunOut;
  forecast: Forecast;
  /** A flagged shot waits: its fix is the primary then, and this steps back. */
  flagged: boolean;
}) {
  const { refresh } = useRunContext();
  const navigate = useNavigate();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  const finalPath = `/runs/${run.id}/final`;
  const total = run.shots.length;
  const approved = run.shots.filter((shot) => shot.status === "APPROVED").length;
  const unapproved = run.shots.filter((shot) => shot.status !== "APPROVED");
  const allApproved = total > 0 && approved === total;
  const reviewable = run.status === "DRAFTS_READY";
  const canFinalize = reviewable && allApproved && !sending;
  // "Approve all": only when every shot left is a render waiting for review.
  const canApproveRest =
    reviewable &&
    !sending &&
    unapproved.length > 0 &&
    unapproved.every((shot) => shot.status === "DRAFT_READY");
  const cost = formatCredits(forecast.finalize_cost);
  const priced = forecast.finalize_cost > 0;

  // The run ended (failed) or stopped at the cap: the notice above says why and what next.
  if (run.status === "FAILED" || run.status === "PAUSED_BUDGET") return null;
  // While clips render the status line carries the count; a dead button would only wait.
  if (run.status === "DRAFTING") return null;
  if (run.status === "FINALIZING" || run.status === "FINAL_READY") {
    return (
      <p className="finalize__moved">
        <Link className="button button--primary" to={finalPath}>
          {run.status === "FINALIZING" ? "See progress" : "See your video"}
        </Link>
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

  const price = priced && <span className="finalize__price num">{cost}</span>;
  const spoken = priced ? `, ${cost} credits` : "";
  // One primary per screen: while a flagged shot waits, its fix is the primary.
  const kind = flagged ? "button finalize__button" : "button button--primary finalize__button";

  return (
    <section id="finalize" className="finalize" aria-label="Full quality">
      {canApproveRest ? (
        <button
          type="button"
          className={kind}
          aria-busy={sending}
          aria-label={
            sending ? undefined : `Approve all ${unapproved.length} and make the final video${spoken}`
          }
          onClick={() => void startFullQuality(unapproved)}
        >
          {sending ? (
            "Starting…"
          ) : (
            <>
              {flagged ? "Approve all as they are" : "Approve all · make final"}
              {price}
            </>
          )}
        </button>
      ) : (
        <button
          id={FINALIZE_BUTTON_ID}
          type="button"
          className={kind}
          disabled={!canFinalize}
          aria-busy={sending}
          aria-label={sending ? undefined : `Make the final video${spoken}`}
          onClick={() => void startFullQuality([])}
        >
          {sending ? (
            "Starting…"
          ) : (
            <>
              Make final video
              {price}
            </>
          )}
        </button>
      )}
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
  brief,
  shot,
  price,
  showActions,
  actionsEnabled,
  onChanged,
  onApproved,
}: {
  runId: string;
  brief: Brief | null;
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
      ? `Redo shot ${number}`
      : `Redo shot ${number}, ${formatCredits(regenerateCost)} credits`;

  const feedbackEnabled =
    actionsEnabled && !busy && shot.status === "DRAFT_READY";
  // Flagged and still waiting: its fix (or Redo) is the screen's one primary.
  const flagged = needsFix(shot);

  /** One LLM call, no credits; the run is re-read so the proposal appears on the card. */
  async function propose(feedback: string) {
    await proposeFeedback(runId, shot.id, feedback);
    await onChanged();
  }

  /** Spends the quote that was shown. A 409 means the price moved: re-read, then let the box say so. */
  async function confirm(change: PromptChangeOut) {
    try {
      await confirmFeedback(runId, shot.id, change.id, change.quote);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) await onChanged();
      throw caught;
    }
    await onChanged();
  }

  async function cancel(change: PromptChangeOut) {
    await cancelFeedback(runId, shot.id, change.id);
    await onChanged();
  }

  // The server only takes feedback on a DRAFT_READY shot (and cancels a shot's open
  // proposals when it is approved), so an approved shot shows no box.
  const feedback = showActions && shot.draft_url && !isApproved && (actionsEnabled || shot.proposal) && (
          <FeedbackBox
            shot={shot}
            enabled={feedbackEnabled}
            primary={flagged}
            onPropose={propose}
            onConfirm={confirm}
            onCancel={cancel}
          />
        );

  return (
    <article className={`take${flagged ? " take--flagged" : ""}`} aria-labelledby={titleId}>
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

      <div className="take__body">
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
          <p className="take__kind">
            <span className={`dot dot--${drafted ? "drafts" : "full-quality"}`} aria-hidden="true" />
            {drafted ? "Draft" : "Full quality"}
          </p>
        </header>
        <p className="take__description">{shot.description}</p>

        {shot.draft_url && <OnBriefChips check={shot.check} covers={shot.covers} brief={brief} />}

        {shot.status === "FAILED" && <p className="take__failed">This render failed.</p>}

        {/* An open suggestion comes before the buttons: it is what to decide first. */}
        {shot.proposal && feedback}

        {showActions && (
          <div className="take__actions">
            <button
              id={approveButtonId(shot.index)}
              type="button"
              className="button button--small"
              disabled={!canApprove}
              aria-label={isApproved ? `Shot ${number} approved` : `Approve shot ${number}`}
              onClick={() => void act("approve")}
            >
              {isApproved && <CheckMark />}
              {isApproved ? "Approved" : "Approve"}
            </button>
            {/* While a suggested change is open, its Apply is the one way to render again; a
                second button for the same prompt would only ask which is which. */}
            {!shot.proposal && !isApproved && (
              <button
                type="button"
                className={`button button--small ${flagged ? "button--primary" : "button--reroll"}`}
                disabled={!canRegenerate}
                aria-label={regenerateLabel}
                onClick={() => void act("regenerate")}
              >
                Redo
                {regenerateCost !== null && (
                  <span className="take__price num">{formatCredits(regenerateCost)}</span>
                )}
              </button>
            )}
          </div>
        )}

        {!shot.proposal && feedback}

        {error && (
          <p className="field__error" role="alert">
            {error}
          </p>
        )}
      </div>
    </article>
  );
}

/** A small check drawn as two strokes, beside "Approved". */
function CheckMark() {
  return (
    <svg className="take__check" viewBox="0 0 12 12" aria-hidden="true">
      <path d="M2.5 6.4 4.9 8.7 9.5 3.6" />
    </svg>
  );
}
