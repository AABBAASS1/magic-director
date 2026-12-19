import { useCallback, useState } from "react";

/** Where the account's monthly credits are kept between visits (this browser only). */
export const MONTHLY_CREDITS_KEY = "ie.monthlyCredits";

/** A whole number of credits above zero, or undefined for anything else (empty, junk). */
function parseCredits(text: string | null): number | undefined {
  if (text === null) return undefined;
  const credits = Number(text);
  return Number.isInteger(credits) && credits > 0 ? credits : undefined;
}

function readStored(): number | undefined {
  try {
    return parseCredits(localStorage.getItem(MONTHLY_CREDITS_KEY));
  } catch {
    return undefined; // storage blocked (private mode): the field just starts empty
  }
}

/**
 * The account's monthly credits, typed once on the Plan screen and remembered, so the
 * tally can show what share of a month one run's budget is. It is a display aid only:
 * nothing about spending depends on it.
 */
export function useMonthlyCredits(): [number | undefined, (credits: number | undefined) => void] {
  const [credits, setCredits] = useState<number | undefined>(readStored);

  const update = useCallback((next: number | undefined) => {
    setCredits(next);
    try {
      if (next === undefined) localStorage.removeItem(MONTHLY_CREDITS_KEY);
      else localStorage.setItem(MONTHLY_CREDITS_KEY, String(next));
    } catch {
      // Storage blocked: the value still applies for this visit.
    }
  }, []);

  return [credits, update];
}
