import { Link, useNavigate } from "react-router-dom";
import type { RunOut } from "../api/types";
import { PauseNotice } from "../components/PauseNotice";
import { useRunContext } from "../layout/runContext";
import "./FinalScreen.css";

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
      <div className="screen screen--wide final">
        <h1 className="screen__title">Final</h1>
        <div className="final__body">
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
              {run.shots.length} shots joined into one{" "}
              <span className="num">{seconds}</span> s video at {run.final_resolution}.
            </p>
            <p className="final__next">
              <Link className="button button--primary" to={`/runs/${run.id}/export`}>
                Continue to export
              </Link>
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (run.status === "FINALIZING") {
    const total = run.shots.length;
    const done = run.shots.filter((shot) => shot.status === "FINAL_READY").length;
    return (
      <div className="screen final">
        <h1 className="screen__title">Final</h1>
        <p className="screen__lead">Rendering full quality, then joining the shots into one video.</p>
        <div className="final__progress">
          <progress
            className="final__bar"
            value={done}
            max={total}
            aria-label="Full-quality shots ready"
          />
          <p className="final__count">
            {done} of {total} shots ready at full quality
          </p>
        </div>
      </div>
    );
  }

  if (run.status === "PAUSED_BUDGET") {
    return (
      <div className="screen final">
        <h1 className="screen__title">Final</h1>
        <PauseNotice run={run} onResumed={resumed} />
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
