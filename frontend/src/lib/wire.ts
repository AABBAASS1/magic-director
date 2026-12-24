export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

/**
 * The curve between two nodes: out of the first one's right edge, into the second one's left
 * edge. Null when there is no room to draw it, which is how a phone's stacked canvas has no
 * wires at all.
 */
export function wirePath(from: Box, to: Box): string | null {
  const x1 = Math.round(from.left + from.width);
  const x2 = Math.round(to.left);
  if (x2 <= x1 || to.width === 0 || from.width === 0) return null;
  const y1 = Math.round(from.top + from.height / 2);
  const y2 = Math.round(to.top + to.height / 2);
  const bend = Math.round((x1 + x2) / 2);
  return `M${x1} ${y1}C${bend} ${y1} ${bend} ${y2} ${x2} ${y2}`;
}

/** A line between two nodes, named by their `data-node`. */
export interface Wire {
  from: string;
  to: string;
  /** `flagged`: this path needs you. `waiting`: nothing has gone down it yet. */
  kind?: "flagged" | "waiting";
}

/** The usual fan: one node into every shot, every shot into the final video. */
export function fanWires(from: string, shots: number, kind?: Wire["kind"]): Wire[] {
  return Array.from({ length: shots }, (_, index) => [
    { from, to: `shot-${index}`, kind },
    { from: `shot-${index}`, to: "final", kind },
  ]).flat() as Wire[];
}
