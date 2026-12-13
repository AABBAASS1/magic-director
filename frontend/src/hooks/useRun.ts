import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getRun } from "../api/client";
import type { RunOut, RunStatus } from "../api/types";

/** How often a rendering run is re-read. Renders take seconds, so 1 s feels live. */
export const POLL_INTERVAL_MS = 1000;

/** Only these statuses change on their own (a background render is running). */
const POLLING_STATUSES: ReadonlySet<RunStatus> = new Set(["DRAFTING", "FINALIZING"]);

export interface UseRunResult {
  run: RunOut | null;
  error: ApiError | null;
  /** Re-read the run now, e.g. after an action, and resume polling if it is rendering. */
  refresh: () => Promise<void>;
}

/** The last answer, tagged with the id it is for, so a new id never shows an old run. */
interface Loaded {
  id: string;
  run: RunOut | null;
  error: ApiError | null;
}

/**
 * Load one run, and keep re-reading it every second while it renders.
 *
 * Polling is a chain of timeouts (one request finishes before the next is scheduled)
 * rather than setInterval, so a slow server never gets overlapping requests.
 */
export function useRun(id: string): UseRunResult {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  // The current id's loader, so refresh() can reach it from outside the effect.
  const loadRef = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function load(): Promise<void> {
      clearTimeout(timer);
      try {
        const run = await getRun(id);
        if (stopped) return; // a late answer after unmount or an id change
        setLoaded({ id, run, error: null });
        if (POLLING_STATUSES.has(run.status)) {
          timer = setTimeout(() => void load(), POLL_INTERVAL_MS);
        }
      } catch (caught) {
        if (stopped) return;
        const error =
          caught instanceof ApiError
            ? caught
            : new ApiError(0, "Could not reach the server. Check that the backend is running.");
        // Keep the last good run on screen; the error says the view may be stale.
        setLoaded((previous) => ({
          id,
          run: previous?.id === id ? previous.run : null,
          error,
        }));
      }
    }

    loadRef.current = load;
    void load();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id]);

  const refresh = useCallback(() => loadRef.current(), []);
  const current = loaded?.id === id ? loaded : null;
  return { run: current?.run ?? null, error: current?.error ?? null, refresh };
}
