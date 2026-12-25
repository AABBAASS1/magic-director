import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ApiError,
  acceptAnchor,
  acceptPreviews,
  approveShot,
  cancelFeedback,
  confirmFeedback,
  finalizeRun,
  proposeFeedback,
  redoStill,
  regenerateAnchor,
  rejectShot,
} from "../api/client";
import type { Brief, Forecast, PromptChangeOut, RunOut, RunStatus, ShotForecast, ShotOut, ShotStatus } from "../api/types";
import { AnchorCard } from "../components/AnchorCard";
import { FeedbackBox } from "../components/FeedbackBox";
import { OnBriefChips } from "../components/OnBriefChips";
import { PreviewBoard } from "../components/PreviewBoard";
import { Progress } from "../components/Progress";
import { PauseNotice } from "../components/PauseNotice";
import { BriefNode } from "../components/BriefNode";
import { Canvas, CanvasColumn, FinalGhost, Ghosts } from "../components/Canvas";
import { type Wire, fanWires } from "../lib/wire";
import { ShotFrame } from "../components/ShotFrame";
import { useRunContext } from "../layout/runContext";
import { firstRenderCost, makingFirstFrame } from "../lib/anchor";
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

/** Ids that let the screen move focus after an approval (critique F10). */
const approveButtonId = (index: number) => `approve-shot-${index}`;
const FINALIZE_BUTTON_ID = "finalize-button";

/**
 * Step 3: review each shot's render, approve it or regenerate it, then render full quality.
 * On the canvas a shot that is fine runs straight on to the final video; a flagged one is
 * drawn large, and its line goes through the fix first.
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

  const making = run.progress && <Progress percent={run.progress.percent} label="Progress" />;

  // The first checkpoint: photos of the main shot, and the user picks one.
  if (run.status === "ANCHOR_READY" || makingFirstFrame(run)) {
    return (
      <div className="screen">
        <h1 className="screen__title">
          {looksTitle(run)}
        </h1>
        {making}
        <Canvas
          layout="frame"
          wires={[
            { from: "brief", to: "first-frame" },
            ...fanWires("first-frame", run.shots.length, "waiting"),
          ]}
        >
          <CanvasColumn>
            <BriefNode brief={run.brief} idea={run.idea} />
          </CanvasColumn>
          <CanvasColumn>
            <AnchorCard
              run={run}
              onAccept={(takeId) => anchorAction(() => acceptAnchor(run.id, takeId))}
              onRegenerate={() => anchorAction(() => regenerateAnchor(run.id))}
            />
          </CanvasColumn>
          <Ghosts shots={run.shots.length} />
          <FinalGhost />
        </Canvas>
      </div>
    );
  }

  // The second: a picture of every shot, still before any clip is bought.
  if (run.status === "PREVIEWS_READY" || run.progress?.making === "pictures") {
    return (
      <div className="screen">
        <h1 className="screen__title">
          {run.status === "PREVIEWS_READY" ? "This is how it will look" : "Making a picture of each shot"}
        </h1>
        {making}
        <Canvas
          layout="drafts"
          wires={[
            { from: "brief", to: "previews" },
            { from: "previews", to: "final", kind: "waiting" },
          ]}
        >
          <CanvasColumn>
            <BriefNode brief={run.brief} idea={run.idea} />
          </CanvasColumn>
          <CanvasColumn>
            <PreviewBoard run={run} onRedo={(shot) => anchorAction(() => redoStill(run.id, shot.id))} />
          </CanvasColumn>
          <CanvasColumn className="finalnode">
            <div className="ghost ghost--final finalnode__frame" data-node="final">
              <span>Final</span>
            </div>
            {run.status === "PREVIEWS_READY" && (
              <MakeClips
                cost={firstRenderCost(forecast)}
                onAccept={() => anchorAction(() => acceptPreviews(run.id))}
              />
            )}
          </CanvasColumn>
        </Canvas>
      </div>
    );
  }

  const flaggedCount = run.shots.filter(needsFix).length;
  const wires = run.shots.flatMap((shot): Wire[] => {
    const node = `shot-${shot.index}`;
    if (needsFix(shot)) {
      return [
        { from: "brief", to: node },
        { from: node, to: `fix-${shot.index}`, kind: "flagged" },
        { from: `fix-${shot.index}`, to: "final", kind: "waiting" },
      ];
    }
    const settled = shot.draft_url !== null && shot.status !== "FAILED";
    return [
      { from: "brief", to: node },
      { from: node, to: "final", kind: settled ? undefined : "waiting" },
    ];
  });

  return (
    <div className="screen">
      <h1 className="screen__title">{draftsTitle(run.status, flaggedCount)}</h1>
      {making}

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

      <Canvas layout="drafts" wires={wires}>
        <CanvasColumn>
          <BriefNode brief={run.brief} idea={run.idea} />
        </CanvasColumn>
        <CanvasColumn>
          <ol className="shots-col" aria-label="Shots">
            {run.shots.map((shot) => (
              <li key={shot.id} id={`shot-${shot.index}`}>
                <ShotNode
                  runId={run.id}
                  brief={run.brief}
                  shot={shot}
                  price={prices.get(shot.index)}
                  rendering={run.status === "DRAFTING"}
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
        </CanvasColumn>
        <CanvasColumn className="finalnode">
          <div className="ghost ghost--final finalnode__frame" data-node="final">
            <span>Final</span>
          </div>
          <p className="finalnode__status">{draftsStatus(run)}</p>
          <FinalizeBar run={run} forecast={forecast} flagged={flaggedCount > 0} />
        </CanvasColumn>
      </Canvas>
      <p ref={announcer} className="visually-hidden" role="status" aria-live="polite" />
    </div>
  );
}

function looksTitle(run: RunOut): string {
  const several = (run.forecast?.takes ?? 1) > 1;
  if (run.status === "ANCHOR_READY") return several ? "Pick the look" : "Check the first frame";
  return several ? "Making photos to pick from" : "Making your first frame";
}

/** The press that buys the first video, with its price. */
function MakeClips({ cost, onAccept }: { cost: number; onAccept: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sent = useRef(false);

  async function accept() {
    if (sent.current) return;
    sent.current = true;
    setBusy(true);
    setError(null);
    try {
      await onAccept();
    } catch (caught) {
      setError(`Not started. ${sentence(errorText(caught))}`);
    } finally {
      sent.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="finalize">
      <button
        id="previews-accept"
        type="button"
        className="button button--primary"
        disabled={busy}
        aria-busy={busy}
        aria-label={busy ? undefined : `Make the clips, ${formatCredits(cost)} credits`}
        onClick={() => void accept()}
      >
        {busy ? (
          "Starting…"
        ) : (
          <>
            Make the clips
            <span className="price num">{formatCredits(cost)}</span>
          </>
        )}
      </button>
      {error && (
        <p className="screen__error finalize__error" role="alert">
          {error}
        </p>
      )}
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

/** The one status line, under the final video's node: what is rendering, or how many are approved. */
function draftsStatus(run: RunOut): string {
  const total = run.shots.length;
  const count = (...statuses: ShotStatus[]) =>
    run.shots.filter((shot) => statuses.includes(shot.status)).length;
  if (run.status === "DRAFTING") {
    return `${count("DRAFT_READY", "APPROVED")} of ${total} ready`;
  }
  if (run.status === "FINALIZING") return "Making the final video";
  if (run.status === "FINAL_READY") return "The final video is ready";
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

  const price = priced && <span className="price num">{cost}</span>;
  const spoken = priced ? `, ${cost} credits` : "";
  // One primary per screen: while a flagged shot waits, its fix is the primary.
  const kind = flagged ? "button" : "button button--primary";

  return (
    <section id="finalize" className="finalize" aria-label="Full quality">
      {canApproveRest ? (
        <button
          type="button"
          className={kind}
          aria-busy={sending}
          aria-label={
            sending
              ? undefined
              : flagged
                ? `Approve all as is and make the final video${spoken}`
                : `Make final, approving all ${unapproved.length}${spoken}`
          }
          onClick={() => void startFullQuality(unapproved)}
        >
          {sending ? (
            "Starting…"
          ) : (
            <>
              {flagged ? "Approve all as is" : "Make final"}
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
          aria-label={sending ? undefined : `Make final${spoken}`}
          onClick={() => void startFullQuality([])}
        >
          {sending ? (
            "Starting…"
          ) : (
            <>
              Make final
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

function ShotNode({
  runId,
  brief,
  shot,
  price,
  rendering,
  showActions,
  actionsEnabled,
  onChanged,
  onApproved,
}: {
  runId: string;
  brief: Brief | null;
  shot: ShotOut;
  price: ShotForecast | undefined;
  /** Clips are still being made in this run. */
  rendering: boolean;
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

  // Flagged and still waiting: its fix (or Redo) is the screen's one primary.
  const flagged = needsFix(shot);
  const redo = (
    <button
      type="button"
      className={`button button--small ${flagged ? "button--primary" : "button--quiet"}`}
      disabled={!canRegenerate}
      aria-label={regenerateLabel}
      onClick={() => void act("regenerate")}
    >
      Redo
      {regenerateCost !== null && (
        <span className="price num">{formatCredits(regenerateCost)}</span>
      )}
    </button>
  );
  const feedbackEnabled =
    actionsEnabled && !busy && shot.status === "DRAFT_READY";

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

  const approve = showActions && actionsEnabled && !isApproved && shot.status !== "FAILED" && (
    <button
      id={approveButtonId(shot.index)}
      type="button"
      className={`button button--small${flagged ? " button--quiet" : ""}`}
      disabled={!canApprove}
      aria-label={flagged ? `Keep it, approve shot ${number}` : `Approve shot ${number}`}
      onClick={() => void act("approve")}
    >
      {flagged ? "Keep it" : "Approve"}
    </button>
  );

  // The server only takes feedback on a DRAFT_READY shot (and cancels a shot's open
  // proposals when it is approved), so an approved shot shows no box.
  const feedback = showActions && shot.draft_url && !isApproved && (actionsEnabled || shot.proposal) && (
    <FeedbackBox
      shot={shot}
      enabled={feedbackEnabled}
      primary={flagged}
      beside={approve}
      onPropose={propose}
      onConfirm={confirm}
      onCancel={cancel}
    />
  );

  const node = `shot-${shot.index}`;
  const frame = (
    <ShotFrame
      src={shot.draft_url}
      poster={shot.still_url}
      label={`Shot ${number} ${drafted ? "draft" : "full-quality render"}`}
      rendering={RENDERING.has(shot.status)}
    />
  );

  const body = (
    <>
      <header className="shotnode__head">
        <h2 id={titleId} className="shotnode__title">
          <span className="visually-hidden">Shot</span> {number}
        </h2>
        {/* A clip that has just landed is checked a moment later: until then, say nothing. */}
        {shot.draft_url && (shot.check || !rendering) && (
          <OnBriefChips check={shot.check} covers={shot.covers} brief={brief} />
        )}
        {isApproved && <p className="shotnode__approved">Approved</p>}
      </header>
      <p className="visually-hidden">{shot.description}</p>
      {!isApproved && <p className="visually-hidden">{SHOT_STATUS_TEXT[shot.status]}</p>}
      <p className="visually-hidden">{drafted ? "Draft" : "Full quality"}</p>

      {shot.status === "FAILED" && <p className="shotnode__failed">This render failed.</p>}

      {/* An open suggestion comes before the buttons: it is what to decide first. */}
      {shot.proposal && feedback}

      {/* While a suggested change is open, its Apply is the one way to render again; a second
          button for the same prompt would only ask which is which. */}
      {/* While clips render nothing can be pressed, so nothing is drawn. */}
      {showActions && actionsEnabled && !isApproved && !shot.proposal && (
        <div className="shotnode__actions">
          {(flagged || shot.status === "FAILED") && redo}
          {approve}
          {!flagged && shot.status !== "FAILED" && redo}
          {feedback}
        </div>
      )}

      {error && (
        <p className="field__error" role="alert">
          {error}
        </p>
      )}
    </>
  );

  if (flagged) {
    return (
      <article className="shotnode shotnode--flagged" aria-labelledby={titleId}>
        <div className="shotnode__big" data-node={node}>
          {frame}
        </div>
        <div className="node shotnode__fix" data-node={`fix-${shot.index}`}>
          {body}
        </div>
      </article>
    );
  }
  return (
    <article className="node shotnode" aria-labelledby={titleId} data-node={node}>
      <div className="shotnode__small">{frame}</div>
      <div className="shotnode__body">{body}</div>
    </article>
  );
}
