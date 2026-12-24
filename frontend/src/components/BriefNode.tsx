import type { Brief } from "../api/types";

/** The brief once the plan is approved: what every shot is checked against, read only. */
export function BriefNode({ brief, idea }: { brief: Brief | null; idea: string }) {
  if (!brief) {
    return (
      <section className="node briefnode" data-node="brief" aria-label="Idea">
        <p>{idea}</p>
      </section>
    );
  }
  return (
    <section className="node briefnode" data-node="brief" aria-label="Brief">
      <p className="briefnode__subject">{brief.subject}</p>
      <ul className="briefnode__items" aria-label="Must show">
        {brief.must_show.map((item) => (
          <li key={item.id}>{item.text}</li>
        ))}
      </ul>
      {brief.avoid.length > 0 && (
        <ul className="briefnode__items" aria-label="Keep out">
          {brief.avoid.map((item) => (
            <li key={item.id}>
              <s>{item.text}</s>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
