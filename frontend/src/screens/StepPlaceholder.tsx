import { STATUS_LABELS, useRunContext } from "../layout/runContext";
import { STEPS, type StepSlug } from "../steps";

/** Placeholder for steps built in Task 16: names the step and the run it belongs to. */
export function StepPlaceholder({ step }: { step: Exclude<StepSlug, "idea" | "plan"> }) {
  const { run } = useRunContext();
  const label = STEPS.find((candidate) => candidate.slug === step)?.label ?? step;

  return (
    <div className="screen">
      <h1 className="screen__title">{label}</h1>
      <p className="screen__lead">{run.idea}</p>
      <p className="screen__status">Status: {STATUS_LABELS[run.status]}</p>
      <p className="screen__pending">This step's controls are not built yet.</p>
    </div>
  );
}
