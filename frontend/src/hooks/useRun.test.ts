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

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** A fetch mock whose answers the test hands out one by one, in any order it likes. */
function mockFetchDeferred() {
  const pending: Array<(response: Response) => void> = [];
  const fetchMock = vi.fn(
    () => new Promise<Response>((resolve) => pending.push(resolve)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, answer: (call: number, body: unknown) => pending[call](jsonResponse(body)) };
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

  it("polls a finished video while an edit renders, and stops when it is done", async () => {
    const edit = { id: "e", request: "", shots: [], quote: 0, new_cap: null, message: null };
    const fetchMock = mockFetchSequence([
      makeRun({ status: "FINAL_READY", edit: { ...edit, status: "rendering" } }),
      makeRun({ status: "FINAL_READY", edit: { ...edit, status: "done" } }),
    ]);
    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(result.current.run?.edit?.status).toBe("done");
    expect(fetchMock).toHaveBeenCalledTimes(2);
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

  it("keeps the last good run when a later read fails", async () => {
    const answers = [jsonResponse(makeRun({ status: "PLANNED" })), jsonResponse({ detail: "boom" }, 500)];
    vi.stubGlobal("fetch", vi.fn(async () => answers.shift()!));

    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    await act(async () => {
      await result.current.refresh();
    });

    expect(result.current.run?.status).toBe("PLANNED");
    expect(result.current.error?.status).toBe(500);
  });

  it("never lets an older answer overwrite a newer one", async () => {
    const { fetchMock, answer } = mockFetchDeferred();

    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    act(() => {
      void result.current.refresh();
    });
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(2);

    // The refresh (newer) answers first, then the first read (older) arrives late.
    await act(async () => {
      answer(1, makeRun({ status: "DRAFTS_READY" }));
      await vi.advanceTimersByTimeAsync(0);
    });
    await act(async () => {
      answer(0, makeRun({ status: "PLANNED" }));
      await vi.advanceTimersByTimeAsync(0);
    });

    expect(result.current.run?.status).toBe("DRAFTS_READY");
  });

  it("never shows the old run after the id changes", async () => {
    const { answer } = mockFetchDeferred();

    const { result, rerender } = renderHook(({ id }) => useRun(id), {
      initialProps: { id: "run-1" },
    });
    await act(async () => {
      answer(0, makeRun({ id: "run-1", status: "PLANNED" }));
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(result.current.run?.id).toBe("run-1");

    rerender({ id: "run-2" });
    expect(result.current.run).toBeNull();

    await act(async () => {
      answer(1, makeRun({ id: "run-2", status: "PLANNED" }));
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(result.current.run?.id).toBe("run-2");
  });

  it("ignores an answer that arrives after unmount and polls no more", async () => {
    const { fetchMock, answer } = mockFetchDeferred();

    const { result, unmount } = renderHook(() => useRun("run-1"));
    await flush();
    unmount();
    await act(async () => {
      answer(0, makeRun({ status: "DRAFTING" }));
      await vi.advanceTimersByTimeAsync(5000);
    });

    expect(result.current.run).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("retries a rendering run after an error with backoff 1 s, 2 s, 4 s, capped at 8 s", async () => {
    // 1 good read while DRAFTING, then 5 failures, then the server is back.
    const plan: Array<RunOut | "fail"> = [
      makeRun({ status: "DRAFTING" }),
      "fail",
      "fail",
      "fail",
      "fail",
      "fail",
      makeRun({ status: "DRAFTING" }),
      "fail",
    ];
    let call = 0;
    const fetchMock = vi.fn(async () => {
      const next = plan[Math.min(call, plan.length - 1)];
      call += 1;
      return next === "fail" ? jsonResponse({ detail: "down" }, 503) : jsonResponse(next);
    });
    vi.stubGlobal("fetch", fetchMock);
    const advance = async (ms: number) => {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });
    };

    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await advance(1000); // normal poll: first failure
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(result.current.error?.status).toBe(503);
    expect(result.current.run?.status).toBe("DRAFTING");

    // Each wait is checked 1 ms short (no request yet) and then exactly on time.
    for (const [delay, callsAfter] of [
      [1000, 3],
      [2000, 4],
      [4000, 5],
      [8000, 6],
      [8000, 7], // capped: never longer than 8 s
    ] as const) {
      await advance(delay - 1);
      expect(fetchMock).toHaveBeenCalledTimes(callsAfter - 1);
      await advance(1);
      expect(fetchMock).toHaveBeenCalledTimes(callsAfter);
    }
    // Call 7 succeeded: error cleared, and the backoff starts again from 1 s.
    expect(result.current.error).toBeNull();

    await advance(1000); // normal poll: call 8 fails
    expect(fetchMock).toHaveBeenCalledTimes(8);
    await advance(999);
    expect(fetchMock).toHaveBeenCalledTimes(8);
    await advance(1);
    expect(fetchMock).toHaveBeenCalledTimes(9);
  });

  it("does not retry after an error when the run was not rendering", async () => {
    const answers = [jsonResponse(makeRun({ status: "PLANNED" })), jsonResponse({ detail: "x" }, 503)];
    const fetchMock = vi.fn(async () => answers.shift() ?? jsonResponse({ detail: "x" }, 503));
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useRun("run-1"));
    await flush();
    await act(async () => {
      await result.current.refresh();
      await vi.advanceTimersByTimeAsync(20000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
