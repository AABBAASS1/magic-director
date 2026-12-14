import { Link, useNavigate } from "react-router-dom";
import type { RunOut, ShotStatus } from "../api/types";
import { MoneyStory } from "../components/MoneyStory";
import { PauseNotice } from "../components/PauseNotice";
import { useRunContext } from "../layout/runContext";
import { formatCredits } from "../lib/format";
import "./FinalScreen.css";

/** Where each shot is while full quality renders. */
const FULL_QUALITY_TEXT: Partial<Record<ShotStatus, string>> = {
  APPROVED: "Waiting for full quality",
  FINALIZING: "Rendering full quality",
  FINAL_READY: "Full quality ready",
  FAILED: "Failed",
};

/**
 * Step 4: full quality renders, then the finished video.
 *
 * Progress comes from the run that RunLayout re-reads every second while it renders.
 * The tally beside this screen switches its savings to "actual" once the run is done.
 */
export function FinalScreen() {
  const { run, refresh } = useRunContext();
  const navigate = useNavigate();
  const draftsPath = `/runs/${run.id}/drafts`;

  /** After a raise, go where the run resumed: drafts render on the Drafts step. */
  async function resumed(next: RunOut) {
    await refresh();
    if (next.status === "DRAFTING" || next.status === "DRAFTS_READY") navigate(draftsPath);
  }

  if (run.status === "FINAL_READY" && run.video_url) {
    const seconds = run.shots.reduce((sum, shot) => sum + shot.seconds, 0);
    return (
      <div className="screen final">
        <h1 className="screen__title">Final</h1>
        <div className="card final__body">
          <video
            className="final__video"
            src={run.video_url}
            aria-label="Final video"
            controls
            playsInline
            preload="metadata"
          />
          <div className="final__side">
            <p className="screen__lead final__idea">{run.idea}</p>
            <p className="final__facts">
              {run.shots.length} shots, <span className="num">{seconds}</span> s,{" "}
              {run.final_resolution}
            </p>
            <p className="final__next">
              <a className="button button--primary" href={run.video_url} download>
                Download MP4
              </a>
              <Link className="text-action" to={`/runs/${run.id}/export`}>
                See the receipt
              </Link>
            </p>
            {run.tally && <MoneyStory tally={run.tally} shots={run.shots} />}
          </div>
        </div>
      </div>
    );
  }

  if (run.status === "FINAL_READY") {
    // Finished, but the answer came without the video's address: re-reading fixes it.
    return (
      <div className="screen final">
        <h1 className="screen__title">Final</h1>
        <p className="screen__error" role="alert">
          The run finished, but the server did not send the video's link. Try again to
          re-read the run.
        </p>
        <p>
          <button type="button" className="button" onClick={() => void refresh()}>
            Try again
          </button>
        </p>
      </div>
    );
  }

  if (run.status === "FINALIZING") {
    const total = run.shots.length;
    const done = run.shots.filter((shot) => shot.status === "FINAL_READY").length;
    const reserved = run.tally?.reserved ?? 0;
    return (
      <div className="screen final">
        <h1 className="screen__title">Final</h1>
        <p className="screen__lead">Rendering full quality, then joining the shots into one video.</p>
        <div className="card final__progress">
          <progress
            className="final__bar"
            value={done}
            max={total}
            aria-label="Full-quality shots ready"
          />
          <p className="final__count" role="status">
            {done} of {total} shots ready at full quality
          </p>
          {reserved > 0 && (
            <p className="final__reserved">
              <span className="num">{formatCredits(reserved)}</span> credits are held for the
              renders in progress.
            </p>
          )}
          <ul className="final__shots" aria-label="Shots">
          {run.shots.map((shot) => (
            <li key={shot.id} className="final__shot">
              <span className="final__shot-name">Shot {shot.index + 1}</span>
              <span
                className={`final__shot-state pill${shot.status === "FINAL_READY" ? " pill--green" : shot.status === "FINALIZING" ? " pill--blue" : shot.status === "FAILED" ? " pill--red" : ""}`}
              >
                {FULL_QUALITY_TEXT[shot.status] ?? "Waiting for full quality"}
              </span>
            </li>
          ))}
          </ul>
        </div>
      </div>
    );
  }

  if (run.status === "PAUSED_BUDGET") {
    return (
      <div className="screen final">
        <h1 className="screen__title">Final</h1>
        <PauseNotice run={run} onResumed={resumed} />
        {run.pause?.stage === "drafts" && (
          <p>
            Full quality has not started: the run paused while rendering drafts.{" "}
            <Link to={draftsPath}>Go to Drafts</Link>
          </p>
        )}
      </div>
    );
  }

  if (run.status === "FAILED") {
    return (
      <div className="screen final">
        <h1 className="screen__title">The final video was not made</h1>
        <p className="screen__error" role="alert">
          This run failed before its final video was ready, and nothing more will be spent
          on it.
        </p>
        <p>
          <Link to={draftsPath}>Back to Drafts</Link> to see each shot, or{" "}
          <Link to="/">start a new run</Link>.
        </p>
      </div>
    );
  }

  return (
    <div className="screen final">
      <h1 className="screen__title">Final</h1>
      <p>
        Full quality starts once every shot is approved on the Drafts step.{" "}
        <Link to={draftsPath}>Go to Drafts</Link>
      </p>
    </div>
  );
}
