import { type ReactNode, useEffect, useEffectEvent, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import type { RunOut, ShotOut, ShotStatus } from "../api/types";
import { MoneyDetail, MoneyLine } from "../components/MoneyStory";
import { PauseNotice } from "../components/PauseNotice";
import { BriefNode } from "../components/BriefNode";
import { EditVideo } from "../components/EditVideo";
import { Canvas, CanvasColumn } from "../components/Canvas";
import { fanWires } from "../lib/wire";
import { Progress } from "../components/Progress";
import { ShotFrame } from "../components/ShotFrame";
import { ShowTheMath } from "../components/ShowTheMath";
import { formatCredits } from "../lib/format";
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
 * The finished video carries its own receipt, so there is no separate export step.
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
    return <FinishedVideo run={run} videoUrl={run.video_url} refresh={refresh} />;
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
        <h1 className="screen__title">Making your final video</h1>
        {run.progress && <Progress percent={run.progress.percent} label="Progress" />}
        <RunCanvas run={run}>
          <div className="final__making" data-node="final">
            <ShotFrame src={null} poster={run.shots[0]?.still_url} label="Final video" rendering />
            <p className="final__count" role="status">
              {done} of {total}
              <span className="visually-hidden"> shots ready</span>
            </p>
          </div>
        </RunCanvas>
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

/** Just past the cut, so rounding can never land on the last frame of the shot before. */
const INSIDE_SHOT = 0.06;

/** Where each shot begins: the server measures the clips; a plan's seconds are only close. */
function shotStarts(shots: ShotOut[]): number[] {
  let planned = 0;
  return shots.map((shot) => {
    const start = shot.starts_at ?? planned;
    planned += shot.seconds;
    return start;
  });
}

/**
 * The finished video, and the box that changes it. The player and the
 * picked shot always agree: picking a shot shows it in the player, and moving the player picks
 * the shot it lands on. Otherwise you could watch one shot and pay to change another.
 */
function FinishedVideo({ run, videoUrl, refresh }: { run: RunOut; videoUrl: string; refresh: () => Promise<void> }) {
  const [picked, setPicked] = useState<string | null>(null);
  const player = useRef<HTMLVideoElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  // The deleted ones still show in the receipt: they were paid for.
  const shots = run.shots.filter(({ removed }) => !removed);
  const seconds = shots.reduce((sum, shot) => sum + shot.seconds, 0);

  // A remake being priced or made is about its own shots, whatever was picked before.
  const { edit } = run;
  const busy = edit?.status === "proposed" || edit?.status === "rendering";
  const targets = busy ? edit.shots.map(({ shot_id }) => shot_id) : picked === null ? [] : [picked];
  const target = targets.length === 1 ? targets[0] : null;
  const starts = shotStarts(shots);

  /** Hold the player on the shot's opening. */
  function show(shotId: string | null) {
    const at = shots.findIndex(({ id }) => id === shotId);
    if (at < 0 || !player.current) return;
    player.current.pause();
    player.current.currentTime = starts[at] === 0 ? 0 : starts[at] + INSIDE_SHOT;
  }

  function choose(shotId: string | null) {
    setPicked(shotId);
    show(shotId);
  }

  function pick(shotId: string) {
    choose(shotId);
    box.current?.focus();
  }

  /** The other way round: play or scrub to a moment, and the shot on screen is the picked one. */
  function follow() {
    const now = onScreen();
    if (!busy && picked !== null && now !== null) setPicked(now);
  }

  function onScreen(): string | null {
    const now = player.current?.currentTime;
    if (now === undefined) return null;
    return shots[starts.findLastIndex((start) => start <= now + 0.01)]?.id ?? null;
  }

  /** A new version opens on what changed and plays it; so does going back, to compare. */
  function opened() {
    const changed = edit?.status === "done" ? edit.shots[0]?.shot_id : undefined;
    show(changed ?? target);
    if (changed) void player.current?.play()?.catch(() => {});
  }

  const showTarget = useEffectEvent(() => show(target));
  const waiting = edit?.status === "proposed" ? edit.id : null;
  useEffect(() => {
    if (waiting) showTarget();
  }, [waiting]);

  return (
    <div className="screen final">
      <h1 className="screen__title">Your video is ready</h1>
      <RunCanvas run={run} chosen={targets} onPick={pick} locked={busy}>
        <video
          ref={player}
          data-node="final"
          className="final__video"
          src={videoUrl}
          poster={shots[0]?.still_url ?? undefined}
          aria-label="Final video"
          controls
          playsInline
          preload="metadata"
          onLoadedMetadata={opened}
          onTimeUpdate={follow}
          onSeeked={follow}
        />
        <div className="final__side">
          <EditVideo
            run={run}
            chosen={picked}
            onChoose={choose}
            refresh={refresh}
            box={box}
            onType={() => player.current?.pause()}
            onScreen={onScreen}
          />
          {run.tally && <MoneyLine tally={run.tally} />}
          <p className="final__next">
            <a className={run.edit?.status === "proposed" ? "button" : "button button--primary"} href={videoUrl} download>
              Download MP4
            </a>
            <Link className="text-action" to="/">
              New video
            </Link>
          </p>
        </div>
      </RunCanvas>
      {/* Everything else about the money and the run, one tap deeper. */}
      <details className="final__receipt">
        <summary className="final__receipt-summary">
          Receipt
          <svg className="final__chevron" viewBox="0 0 12 12" aria-hidden="true">
            <path d="M3 4.5 6 7.5l3-3" />
          </svg>
        </summary>
        <div className="node final__receipt-body">
          <div>
            <p className="final__facts">
              {shots.length} shots, <span className="num">{seconds}</span> s,{" "}
              {run.final_resolution}
            </p>
            <CostPerShot shots={run.shots} />
          </div>
          {run.tally && <MoneyDetail tally={run.tally} shots={run.shots} />}
          <Receipt shots={run.shots} />
        </div>
      </details>
    </div>
  );
}

/** The whole run on the canvas: the brief, its shots, and the final video as `children`. */
function RunCanvas({
  run,
  chosen = [],
  onPick,
  locked = false,
  children,
}: {
  run: RunOut;
  /** The shots a change is about. */
  chosen?: string[];
  /** Given once the video is done: pressing a shot then picks it. */
  onPick?: (shotId: string) => void;
  /** A change is waiting or running, so another shot can't be picked. */
  locked?: boolean;
  children: ReactNode;
}) {
  const remaking = new Set(run.edit?.status === "rendering" ? run.edit.shots.map(({ shot_id }) => shot_id) : []);
  const finished = run.status === "FINAL_READY";
  const shown = run.shots.filter(({ removed }) => !removed);
  const nodes = new Set(["brief", "final", ...shown.map(({ index }) => `shot-${index}`)]);
  const there = fanWires("brief", run.shots.length).filter(({ from, to }) => nodes.has(from) && nodes.has(to));
  const wires = there.map((wire) => {
    const shot = run.shots.find(({ index }) => wire.from === `shot-${index}`);
    return shot && !finished && shot.status !== "FINAL_READY"
      ? { ...wire, kind: "waiting" as const }
      : wire;
  });
  return (
    <Canvas layout="final" wires={wires}>
      <CanvasColumn>
        <BriefNode brief={run.brief} idea={run.idea} />
      </CanvasColumn>
      <CanvasColumn>
        <ol className="final__shots" aria-label="Shots">
          {shown.map((shot) => (
            <li key={shot.id} data-node={`shot-${shot.index}`}>
              <ShotFrame
                src={shot.final_url ?? shot.draft_url}
                label={`Shot ${shot.index + 1}`}
                rendering={shot.status === "FINALIZING" || remaking.has(shot.id)}
                dimmed={!finished && shot.status !== "FINAL_READY"}
                pick={
                  onPick && {
                    label: `Change shot ${shot.index + 1}`,
                    picked: chosen.includes(shot.id),
                    disabled: locked,
                    onPick: () => onPick(shot.id),
                  }
                }
              />
              <span className="visually-hidden">
                Shot {shot.index + 1}: {FULL_QUALITY_TEXT[shot.status] ?? "Waiting for full quality"}
              </span>
            </li>
          ))}
        </ol>
      </CanvasColumn>
      <CanvasColumn className="final__body">{children}</CanvasColumn>
    </Canvas>
  );
}

/** What each shot was really charged, and the backend's formula for it, verbatim. */
function CostPerShot({ shots }: { shots: ShotOut[] }) {
  return (
    <>
      <table className="final__costs" aria-label="Credits by shot">
        <tbody>
          {shots.map((shot) => (
            <tr key={shot.id}>
              <th scope="row">Shot {shot.index + 1}</th>
              <td>{rendersText(shot)}</td>
              <td className="num">{formatCredits(shot.spent)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <ShowTheMath>
        <ul className="final__formulas">
          {shots.map((shot) => (
            <li key={shot.id}>
              <span className="math__term">Shot {shot.index + 1}</span>{" "}
              <span>{shot.spent_formula}</span>
            </li>
          ))}
        </ul>
      </ShowTheMath>
    </>
  );
}

/**
 * What a shot rendered: a drafted shot's drafts plus its full-quality render; a shot that
 * skipped the draft only ever rendered at full quality.
 */
function rendersText(shot: ShotOut): string {
  const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;
  const made =
    shot.policy === "draft"
      ? `${count(shot.draft_attempts, "draft")}, 1 full quality`
      : `${shot.draft_attempts} full quality`;
  return shot.remakes > 0 ? `${made}, ${count(shot.remakes, "remake")}` : made;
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
