import { Link } from "react-router-dom";
import { videoUrl } from "../api/client";
import { useRunContext } from "../layout/runContext";
import { formatCredits } from "../lib/format";
import { runStepLabel, runStepPath } from "../steps";
import "./ExportScreen.css";

/**
 * The name the download is saved under. The backend's /video route sends the same name
 * (imagine-engine-<first 8 characters of the run id>.mp4); shown here so people know
 * which file to look for.
 */
function fileName(runId: string): string {
  return `imagine-engine-${runId.slice(0, 8)}.mp4`;
}

/**
 * Step 5: take the video away. Phase 1 offers one export, Download MP4; the other
 * options arrive in Phase 5, so none are shown until they work.
 */
export function ExportScreen() {
  const { run } = useRunContext();

  if (run.status !== "FINAL_READY") {
    return (
      <div className="screen">
        <h1 className="screen__title">Export</h1>
        <p>
          The final video is not ready yet, so there is nothing to download.{" "}
          <Link to={runStepPath(run.id, run.status)}>Go to {runStepLabel(run.status)}</Link>
        </p>
      </div>
    );
  }

  const name = fileName(run.id);
  const tally = run.tally;

  return (
    <div className="screen export">
      <h1 className="screen__title">Export</h1>
      <div className="export__file">
        <a className="button button--primary export__download" href={videoUrl(run.id)} download={name}>
          Download MP4
        </a>
        <p className="export__name">{name}</p>
      </div>
      {tally && (
        <p className="export__receipt">
          Spent <span className="num">{formatCredits(tally.spent)}</span> of{" "}
          <span className="num">{formatCredits(tally.predicted)}</span> predicted credits. Saved{" "}
          <span className="num">{formatCredits(tally.saved)}</span> ({tally.basis}).
        </p>
      )}
    </div>
  );
}
