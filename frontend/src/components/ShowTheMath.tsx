import type { ReactNode } from "react";

/**
 * Every number on screen can be checked by hand, but the formulas don't need to be in
 * the way: each area keeps them one level deeper, behind this one disclosure, closed by
 * default. The formulas inside are the backend's, verbatim.
 */
export function ShowTheMath({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <details className={className ? `math ${className}` : "math"}>
      <summary className="math__summary">Show the math</summary>
      <div className="math__body">{children}</div>
    </details>
  );
}
