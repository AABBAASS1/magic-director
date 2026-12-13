import { afterEach, describe, expect, it, vi } from "vitest";
import { request } from "./client";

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
