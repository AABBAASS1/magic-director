import { Link, useNavigate } from "react-router-dom";
import type { RunOut, ShotOut, ShotStatus } from "../api/types";
import { MoneyDetail, MoneyLine } from "../components/MoneyStory";
import { PauseNotice } from "../components/PauseNotice";
import { useRunContext } from "../layout/runContext";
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
        <h1 className="screen__title">Your video is ready</h1>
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
            {run.tally && <MoneyLine tally={run.tally} />}
            <p className="final__next">
              <a className="button button--primary" href={run.video_url} download>
                Download MP4
              </a>
            </p>
            {/* Everything else about the money and the run, one tap deeper. */}
            <details className="final__receipt">
              <summary className="final__receipt-summary">
                Receipt
                <svg className="final__chevron" viewBox="0 0 12 12" aria-hidden="true">
                  <path d="M3 4.5 6 7.5l3-3" />
                </svg>
              </summary>
              <div className="final__receipt-body">
                <p className="final__facts">
                  {run.shots.length} shots, <span className="num">{seconds}</span> s,{" "}
                  {run.final_resolution}
                </p>
                {run.tally && <MoneyDetail tally={run.tally} shots={run.shots} />}
                <Receipt shots={run.shots} />
                <p>
                  <Link className="final__export" to={`/runs/${run.id}/export`}>
                    Cost per shot
                  </Link>
                </p>
              </div>
            </details>
          </div>
        </div>
      </div>
    );
  }

  if (run.status === "FINAL_READY") {
    // Finished, but the answer came without the video's address: re-reading fixes it.
    return (
      <div className="screen final">
        <h1 className="screen__title">Your final video</h1>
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
    return (
      <div className="screen final">
        <header className="final__header">
          <h1 className="screen__title">Making your final video</h1>
        </header>
        <div className="final__progress">
          <progress
            className="final__bar"
            value={done}
            max={total}
            aria-label="Full-quality shots ready"
          />
          <p className="final__count" role="status">
            {done} of {total} shots ready
          </p>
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
        <h1 className="screen__title">Your final video</h1>
        <PauseNotice run={run} onResumed={resumed} />
        {run.pause?.stage === "drafts" && (
          <p>Full quality has not started: the run paused while rendering drafts.</p>
        )}
      </div>
    );
  }

  if (run.status === "FAILED") {
    return (
      <div className="screen final">
        <h1 className="screen__title">The final video was not made</h1>
        <p className="screen__error" role="alert">
          {run.failure_reason ?? "This run failed before its final video was ready."} Nothing
          more will be spent on it.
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
      <h1 className="screen__title">Your final video</h1>
      <p className="screen__lead">Full quality starts once every clip is approved.</p>
    </div>
  );
}

/**
 * What changed along the way: every applied prompt rewrite, by shot, with what was asked
 * and why it was made. Cancelled rewrites changed nothing, so they are not here. The
 * before and after prompts are one tap deeper.
 */
function Receipt({ shots }: { shots: ShotOut[] }) {
  const changed = shots
    .map((shot) => ({
      shot,
      changes: shot.history.filter((change) => change.status === "applied").reverse(),
    }))
    .filter((entry) => entry.changes.length > 0);
  if (changed.length === 0) return null;

  return (
    <section className="receipt" aria-labelledby="receipt-title">
      <h2 id="receipt-title" className="receipt__title">
        What changed
      </h2>
      <ul className="receipt__shots">
        {changed.map(({ shot, changes }) => (
          <li key={shot.id} className="receipt__shot">
            <h3 className="receipt__shot-title">Shot {shot.index + 1}</h3>
            <ul className="receipt__changes">
              {changes.map((change) => (
                <li key={change.id} className="receipt__change">
                  <p className="receipt__asked">{change.source === "check" ? "Suggested fix from the check" : change.feedback}</p>
                  <p className="receipt__why">{change.reason}</p>
                  <details className="receipt__prompts">
                    <summary>See prompt</summary>
                    <p>
                      <span className="receipt__tag">Before</span> {change.old_prompt}
                    </p>
                    <p>
                      <span className="receipt__tag">After</span> {change.new_prompt}
                    </p>
                  </details>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}
