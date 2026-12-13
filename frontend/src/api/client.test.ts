import { afterEach, describe, expect, it, vi } from "vitest";
import { approveRun, request } from "./client";

describe("request", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("keeps the caller's headers and adds the JSON content type for a body", async () => {
    const fetchMock = vi.fn(async (_path: string, _init?: RequestInit) => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await request("/api/x", {
      method: "POST",
      body: "{}",
      headers: { "x-request-note": "kept" },
    });

    const init = fetchMock.mock.calls[0][1] ?? {};
    const headers = new Headers(init.headers);
    expect(headers.get("x-request-note")).toBe("kept");
    expect(headers.get("content-type")).toBe("application/json");
  });
});

describe("approveRun", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends the budget and forecast total the user saw", async () => {
    const fetchMock = vi.fn(async (_path: string, _init?: RequestInit) => new Response("{}", { status: 202 }));
    vi.stubGlobal("fetch", fetchMock);

    await approveRun("run 1", { budget: 2500, forecast_total: 1872 });

    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/runs/run%201/approve");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ budget: 2500, forecast_total: 1872 });
  });
});
