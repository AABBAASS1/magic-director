import "./Progress.css";

/**
 * How far the work is. "About" because it is an estimate: Magic Hour and the planner report
 * no progress, so the backend works it out from finished steps and how long they usually take.
 */
export function Progress({ percent, label }: { percent: number; label: string }) {
  return (
    <div
      className="progress"
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      aria-valuetext={`About ${percent}%`}
    >
      <span className="progress__track">
        <span className="progress__done" style={{ transform: `scaleX(${percent / 100})` }} />
      </span>
      <span className="progress__text">
        About <span className="num">{percent}%</span>
      </span>
    </div>
  );
}
