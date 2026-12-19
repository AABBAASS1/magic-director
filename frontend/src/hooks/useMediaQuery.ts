import { useEffect, useState } from "react";

/** The tally collapses below this width (the same breakpoint as the one-column layout). */
export const NARROW_QUERY = "(max-width: 900px)";

function matches(query: string): boolean {
  // Older browsers and jsdom may lack matchMedia: treat that as "does not match".
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia(query).matches
    : false;
}

/** Whether a CSS media query matches now, updated when the viewport changes. */
export function useMediaQuery(query: string): boolean {
  const [matched, setMatched] = useState(() => matches(query));

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const list = window.matchMedia(query);
    const onChange = () => setMatched(list.matches);
    onChange();
    list.addEventListener("change", onChange);
    return () => list.removeEventListener("change", onChange);
  }, [query]);

  return matched;
}
