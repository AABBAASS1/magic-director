import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getRun } from "../api/client";
import type { RunOut, RunStatus } from "../api/types";

/** How often a rendering run is re-read. Renders take seconds, so 1 s feels live. */
export const POLL_INTERVAL_MS = 1000;

/** After a failed read of a rendering run, wait 1 s, 2 s, 4 s, then 8 s at most. */
export const RETRY_FIRST_MS = 1000;
export const RETRY_MAX_MS = 8000;

/** Only these statuses change on their own (a background render is running). */
const POLLING_STATUSES: ReadonlySet<RunStatus> = new Set(["DRAFTING", "FINALIZING"]);

/** A finished video being changed keeps its status, so its edit says it is still moving. */
function isMoving(run: RunOut): boolean {
  return POLLING_STATUSES.has(run.status) || run.edit?.status === "rendering";
}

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
 *
 * If a read fails while the run was rendering (say the backend restarts mid-draft), it
 * keeps trying with a doubling wait, so the screen recovers on its own when the server
 * is back. A refresh() can still overlap a poll, so every request gets a number and only
 * the newest one may change the state.
 */
export function useRun(id: string): UseRunResult {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  // The current id's loader, so refresh() can reach it from outside the effect.
  const loadRef = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let latestRequest = 0;
    let retryDelay = RETRY_FIRST_MS;
    // Was the last run we read successfully still rendering? Decides whether to retry after errors.
    let moving = false;

    async function load(): Promise<void> {
      clearTimeout(timer);
      latestRequest += 1;
      const request = latestRequest;
      // Stale: unmounted, id changed, or a newer request has been sent since this one.
      const isStale = () => stopped || request !== latestRequest;
      try {
        const run = await getRun(id);
        if (isStale()) return;
        moving = isMoving(run);
        retryDelay = RETRY_FIRST_MS;
        setLoaded({ id, run, error: null });
        if (moving) {
          timer = setTimeout(() => void load(), POLL_INTERVAL_MS);
        }
      } catch (caught) {
        if (isStale()) return;
        if (moving) {
          timer = setTimeout(() => void load(), retryDelay);
          retryDelay = Math.min(retryDelay * 2, RETRY_MAX_MS);
        }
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
