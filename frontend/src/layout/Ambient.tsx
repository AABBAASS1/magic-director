import "./Ambient.css";

/**
 * The dusk sky behind every screen: indigo and violet light and low clouds drifting
 * slowly over a warm horizon. Purely decorative (hidden from assistive tech). While the backend is
 * making something, a brighter light fades in, so the room itself shows work is happening.
 */
export function Ambient({ working }: { working: boolean }) {
  return (
    <div className={`ambient${working ? " ambient--working" : ""}`} aria-hidden="true">
      <span className="ambient__light ambient__light--indigo" />
      <span className="ambient__light ambient__light--violet" />
      <span className="ambient__light ambient__light--horizon" />
      <span className="ambient__cloud ambient__cloud--high" />
      <span className="ambient__cloud ambient__cloud--low" />
      <span className="ambient__light ambient__light--work" />
    </div>
  );
}
