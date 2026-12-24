import "./Ambient.css";

/** The front door's dusk: a low horizon that slowly warms and cools. Decorative. */
export function Ambient() {
  return (
    <div className="ambient" aria-hidden="true">
      <span className="ambient__glow" />
      <span className="ambient__line" />
    </div>
  );
}
