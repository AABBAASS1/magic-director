import type { Brief, BriefVerdictOut } from "../api/types";
import "./OnBriefChips.css";

function Mark({ kind }: { kind: "seen" | "missing" | "unclear" }) {
  return (
    <svg className="chip__mark" viewBox="0 0 12 12" aria-hidden="true">
      {kind === "seen" && <path d="M2.4 6.4l2.3 2.3 4.9-5.2" />}
      {kind === "missing" && <path d="M3 3l6 6M9 3l-6 6" />}
      {kind === "unclear" && <path d="M3 6h6" />}
    </svg>
  );
}

/**
 * What the vision check saw in this shot's draft, one mark per brief item the shot covers.
 * A seen item is only a tick (its name is spoken, and shown on hover); a missing one says so
 * in words, in the flag's orange. No verdict is said quietly: "Not checked" never blocks anything.
 */
export function OnBriefChips({
  check,
  covers,
  brief,
}: {
  check: BriefVerdictOut | null;
  covers: string[];
  brief: Brief | null;
}) {
  if (check === null) return <p className="chips__quiet">Not checked</p>;

  const names = new Map<string, string>([
    ...(brief?.must_show ?? []).map((item): [string, string] => [item.id, item.text]),
    ...(brief?.avoid ?? []).map((item): [string, string] => [item.id, item.text]),
  ]);
  const nameOf = (id: string) => names.get(id) ?? id;

  const items = check.items.filter((item) => covers.includes(item.id));
  if (items.length === 0 && check.avoid_seen.length === 0 && !check.broken) {
    return <p className="chips__quiet">{check.flagged ? check.label : "On brief"}</p>;
  }

  return (
    <ul className="chips" aria-label="On-brief check">
      {items.map((item) => (
        <li
          key={item.id}
          className={`chip chip--${item.state}`}
          title={item.state === "seen" ? nameOf(item.id) : item.note || undefined}
        >
          <Mark kind={item.state} />
          {item.state === "seen" && <span className="visually-hidden">Seen:</span>}
          {item.state === "missing" && <span className="visually-hidden">Missing:</span>}
          {item.state === "unclear" && <span className="visually-hidden">Unclear:</span>}
          <span className={item.state === "seen" ? "visually-hidden" : undefined}>
            {item.state === "missing" ? `${nameOf(item.id)} missing` : nameOf(item.id)}
          </span>
        </li>
      ))}
      {check.avoid_seen.map((item) => (
        <li key={item.id} className="chip chip--missing" title={item.note || undefined}>
          <Mark kind="missing" />
          {`${nameOf(item.id)} showed up`}
        </li>
      ))}
      {check.broken && (
        <li className="chip chip--missing">
          <Mark kind="missing" />
          {check.broken}
        </li>
      )}
    </ul>
  );
}
