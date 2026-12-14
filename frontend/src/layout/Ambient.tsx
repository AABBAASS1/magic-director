import "./Ambient.css";

/**
 * The moving mist behind every screen: soft light drifting slowly, like footage
 * developing. Purely decorative (hidden from assistive tech). While the backend is
 * making something, a brighter light fades in, so the room itself shows work is happening.
 */
export function Ambient({ working }: { working: boolean }) {
  return (
    <div className={`ambient${working ? " ambient--working" : ""}`} aria-hidden="true">
      <span className="ambient__light ambient__light--sky" />
      <span className="ambient__light ambient__light--lilac" />
      <span className="ambient__light ambient__light--mist" />
      <span className="ambient__light ambient__light--warm" />
      <span className="ambient__light ambient__light--work" />
      <span className="ambient__streak" />
    </div>
  );
}
