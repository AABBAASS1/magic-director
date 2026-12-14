import { Link } from "react-router-dom";
import type { ShotOut } from "../api/types";
import { videoUrl } from "../api/client";
import { SavingsBars } from "../components/Charts";
import { BaselineCheck, ForecastCheck } from "../components/MoneyStory";
import { ShowTheMath } from "../components/ShowTheMath";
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

function plural(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`;
}

/**
 * What a shot rendered, in words: a drafted shot's drafts plus its full-quality render;
 * a shot that skipped the draft only ever rendered at full quality. Counts, not money:
 * the money is the backend's spent_formula beside it.
 */
function rendersText(shot: ShotOut): string {
  const full = plural(1, "full-quality render", "full-quality renders");
  if (shot.policy === "draft") {
    return `${plural(shot.draft_attempts, "draft", "drafts")}, ${full}`;
  }
  return plural(shot.draft_attempts, "full-quality render", "full-quality renders");
}

/**
 * Step 5: the receipt and the file. Every credit figure comes from the backend: each
 * shot's real charges, the tally's spent, and the forecast the run was approved at.
 * Phase 1 offers one export, Download MP4; the others arrive in Phase 5.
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
      <div className="card export__file">
        <div className="export__download-row">
          <a
            className="button button--primary export__download"
            href={videoUrl(run.id)}
            download={name}
          >
            Download MP4
          </a>
          <p className="export__name">{name}</p>
        </div>
        {tally && tally.baseline_actual !== null && (
          <SavingsBars baseline={tally.baseline_actual} spent={tally.spent} saved={tally.saved} />
        )}
      </div>

      <section className="card export__receipt" aria-labelledby="receipt-title">
      <h2 id="receipt-title" className="card__title">
        Receipt
      </h2>
      <table className="receipt" aria-label="Credits by shot">
        <thead>
          <tr>
            <th scope="col">Shot</th>
            <th scope="col">Draft decision</th>
            <th scope="col">Renders</th>
            <th scope="col" className="receipt__credits">
              Credits
            </th>
          </tr>
        </thead>
        <tbody>
          {run.shots.map((shot) => (
            <tr key={shot.id}>
              <th scope="row">Shot {shot.index + 1}</th>
              <td>
                <span className={`pill ${shot.policy === "draft" ? "pill--teal" : "pill--blue"}`}>
                  {shot.policy === "draft" ? "Draft first" : "Full quality, draft skipped"}
                </span>
              </td>
              <td>{rendersText(shot)}</td>
              <td className="receipt__credits num">{formatCredits(shot.spent)}</td>
            </tr>
          ))}
        </tbody>
        {tally && (
          <tfoot>
            <tr className="receipt__total">
              <th scope="row" colSpan={3}>
                Spent (actual)
              </th>
              <td className="receipt__credits num">{formatCredits(tally.spent)}</td>
            </tr>
          </tfoot>
        )}
      </table>

      {tally && <BaselineCheck tally={tally} className="export__check" />}
      {tally && <ForecastCheck tally={tally} className="export__check export__check--quiet" />}

      {/* Each shot's charge: the backend's count × unit price, verbatim. */}
      <ShowTheMath>
        <ul className="export__formulas">
          {run.shots.map((shot) => (
            <li key={shot.id}>
              <span className="math__term">Shot {shot.index + 1}</span>{" "}
              <span>{shot.spent_formula}</span>
            </li>
          ))}
        </ul>
      </ShowTheMath>
      </section>

      <p className="export__new">
        <Link className="text-action" to="/">
          Start a new run
        </Link>
      </p>
    </div>
  );
}
