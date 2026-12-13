import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { makeRun } from "../test/fixtures";
import type { RunOut } from "../api/types";
import { useRun } from "./useRun";

/** A fetch mock that answers each GET with the next run in the list (the last one repeats). */
function mockFetchSequence(runs: RunOut[]) {
  let call = 0;
  const fetchMock = vi.fn(async () => {
    const run = runs[Math.min(call, runs.length - 1)];
    call += 1;
    return new Response(JSON.stringify(run), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** Let pending promises (fetch, res.json, setState) settle under fake timers. */
async function flush() {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
}

describe("useRun", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("polls while DRAFTING and stops at DRAFTS_READY", async () => {
    const fetchMock = mockFetchSequence([
      makeRun({ status: "DRAFTING" }),
      makeRun({ status: "DRAFTING" }),
      makeRun({ status: "DRAFTS_READY" }),
    ]);

    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith("/api/runs/run-1", expect.anything());
    expect(result.current.run?.status).toBe("DRAFTING");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(result.current.run?.status).toBe("DRAFTS_READY");

    // Settled: no more requests however long we wait.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("does not poll a PLANNED run", async () => {
    const fetchMock = mockFetchSequence([makeRun({ status: "PLANNED" })]);

    renderHook(() => useRun("run-1"));
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("reports an error with the server's detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "Run nope not found" }), { status: 404 }),
      ),
    );

    const { result } = renderHook(() => useRun("nope"));
    await flush();
    expect(result.current.run).toBeNull();
    expect(result.current.error?.status).toBe(404);
    expect(result.current.error?.message).toBe("Run nope not found");
  });

  it("refresh fetches again and restarts polling", async () => {
    const fetchMock = mockFetchSequence([
      makeRun({ status: "PLANNED" }),
      makeRun({ status: "DRAFTING" }),
      makeRun({ status: "DRAFTS_READY" }),
    ]);

    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    await act(async () => {
      await result.current.refresh();
    });
    expect(result.current.run?.status).toBe("DRAFTING");

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(result.current.run?.status).toBe("DRAFTS_READY");
  });
});
