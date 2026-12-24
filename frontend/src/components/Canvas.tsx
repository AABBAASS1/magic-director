import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { wirePath } from "../lib/wire";
import "./Canvas.css";

/** A line between two nodes, named by their `data-node`. */
export interface Wire {
  from: string;
  to: string;
  /** `flagged`: this path needs you. `waiting`: nothing has gone down it yet. */
  kind?: "flagged" | "waiting";
}

/**
 * The run as a board: the brief on the left, its shots in the middle, the final video on the
 * right, and lines that show what feeds what. Nodes are ordinary elements in a grid that carry
 * a `data-node` name; the lines are measured from them, so they are decoration only and the
 * page reads in order without them. On a phone the columns stack and the lines go.
 */
export function Canvas({
  layout,
  wires,
  children,
}: {
  /** Picks the column widths: "idea", "plan", "frame", "drafts" or "final". */
  layout: "idea" | "plan" | "frame" | "drafts" | "final";
  wires: Wire[];
  children: ReactNode;
}) {
  const board = useRef<HTMLDivElement>(null);
  const [paths, setPaths] = useState<{ d: string; kind: Wire["kind"]; key: string }[]>([]);
  // The wires are rebuilt on every render; only a change in what they say should re-measure.
  const spec = JSON.stringify(wires);

  useLayoutEffect(() => {
    const root = board.current;
    if (!root) return;
    const measure = () => {
      const origin = root.getBoundingClientRect();
      const boxOf = (name: string) => {
        const node = root.querySelector(`[data-node="${name}"]`);
        if (!node) return null;
        const { left, top, width, height } = node.getBoundingClientRect();
        return { left: left - origin.left, top: top - origin.top, width, height };
      };
      const next = (JSON.parse(spec) as Wire[]).flatMap(({ from, to, kind }) => {
        const start = boxOf(from);
        const end = boxOf(to);
        const d = start && end && wirePath(start, end);
        return d ? [{ d, kind, key: `${from}-${to}` }] : [];
      });
      setPaths((old) => (JSON.stringify(old) === JSON.stringify(next) ? old : next));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    for (const node of root.querySelectorAll("[data-node]")) observer.observe(node);
    return () => observer.disconnect();
  }, [spec]);

  return (
    <div ref={board} className={`canvas canvas--${layout}`}>
      <svg className="canvas__wires" aria-hidden="true">
        {paths.map((path) => (
          <path key={path.key} d={path.d} className={`wire wire--${path.kind ?? "done"}`} />
        ))}
      </svg>
      {children}
    </div>
  );
}

/** One column of the canvas; its nodes sit in the middle of the board's height. */
export function CanvasColumn({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={`canvas__column${className ? ` ${className}` : ""}`}>{children}</div>;
}

/** Steps not reached yet, as empty outlines: where the shots and the video will land. */
export function Ghosts({ shots }: { shots: number }) {
  return (
    <CanvasColumn className="canvas__column--ghosts">
      {Array.from({ length: shots }, (_, index) => (
        <span key={index} className="ghost" data-node={`shot-${index}`} aria-hidden="true" />
      ))}
    </CanvasColumn>
  );
}

export function FinalGhost() {
  return (
    <CanvasColumn className="canvas__column--ghosts">
      <span className="ghost ghost--final" data-node="final" aria-hidden="true" />
    </CanvasColumn>
  );
}

/** The usual fan: one node into every shot, every shot into the final video. */
export function fanWires(from: string, shots: number, kind?: Wire["kind"]): Wire[] {
  return Array.from({ length: shots }, (_, index) => [
    { from, to: `shot-${index}`, kind },
    { from: `shot-${index}`, to: "final", kind },
  ]).flat() as Wire[];
}
