import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  acceptAnchor,
  approveRun,
  cancelFeedback,
  confirmFeedback,
  editBrief,
  proposeFeedback,
  regenerateAnchor,
  request,
  uploadAnchor,
} from "./client";
import type { Brief } from "./types";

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

const brief: Brief = {
  subject: "a runner",
  product: null,
  setting: "a city at dusk",
  style: "handheld",
  hook: "she laces up",
  must_show: [{ id: "m1", text: "the logo" }],
  avoid: [],
};

function stubFetch(status = 200, body: BodyInit | null = "{}") {
  const fetchMock = vi.fn(async (_path: string, _init?: RequestInit) => new Response(body, { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("phase 2 calls", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("editBrief PUTs the brief as JSON", async () => {
    const fetchMock = stubFetch();
    await editBrief("run 1", brief);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/runs/run%201/brief");
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual(brief);
    expect(new Headers(init?.headers).get("content-type")).toBe("application/json");
  });

  it("uploadAnchor sends multipart field 'file' and leaves the content type to the browser", async () => {
    const fetchMock = stubFetch();
    const file = new File([new Uint8Array([1, 2, 3])], "me.png", { type: "image/png" });
    await uploadAnchor("r1", file);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/runs/r1/anchor");
    expect(init?.method).toBe("POST");
    const form = init?.body;
    expect(form).toBeInstanceOf(FormData);
    expect(form instanceof FormData ? form.get("file") : null).toBeInstanceOf(File);
    expect(new Headers(init?.headers).has("content-type")).toBe(false);
  });

  it("uploadAnchor surfaces a 413 or 422 as ApiError with the server's message", async () => {
    stubFetch(413, JSON.stringify({ detail: "The file is larger than 10 MB." }));
    const file = new File([new Uint8Array([1])], "big.png", { type: "image/png" });
    const error = await uploadAnchor("r1", file).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(413);
    expect((error as ApiError).message).toBe("The file is larger than 10 MB.");
    stubFetch(422, JSON.stringify({ detail: "Use a PNG or JPEG." }));
    const second = await uploadAnchor("r1", file).catch((e: unknown) => e);
    expect((second as ApiError).status).toBe(422);
    expect((second as ApiError).message).toBe("Use a PNG or JPEG.");
  });

  it("regenerateAnchor and acceptAnchor POST without a body", async () => {
    const fetchMock = stubFetch(202);
    await regenerateAnchor("r1");
    await acceptAnchor("r1");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/runs/r1/anchor/regenerate");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/runs/r1/anchor/accept");
    for (const [, init] of fetchMock.mock.calls) {
      expect(init?.method).toBe("POST");
      expect(init?.body).toBeUndefined();
    }
  });

  it("proposeFeedback POSTs {feedback} and returns the change", async () => {
    const fetchMock = stubFetch(201, JSON.stringify({ id: "c1" }));
    const change = await proposeFeedback("r 1", "s/1", "more energy");
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/runs/r%201/shots/s%2F1/feedback");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ feedback: "more energy" });
    expect(change).toEqual({ id: "c1" });
  });

  it("confirmFeedback sends the quote the user saw", async () => {
    const fetchMock = stubFetch(202);
    await confirmFeedback("r1", "s1", "c1", 192);
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/runs/r1/shots/s1/feedback/c1/confirm");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ quote: 192 });
  });

  it("confirmFeedback surfaces a 409 as ApiError with status 409", async () => {
    stubFetch(409, JSON.stringify({ detail: "The price changed." }));
    const error = await confirmFeedback("r1", "s1", "c1", 192).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(409);
  });

  it("cancelFeedback POSTs and tolerates the empty 204 answer", async () => {
    const fetchMock = stubFetch(204, null);
    await expect(cancelFeedback("r1", "s1", "c1")).resolves.toBeUndefined();
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe("/api/runs/r1/shots/s1/feedback/c1/cancel");
    expect(init?.method).toBe("POST");
  });

  it("a 502 planner error keeps the server's detail", async () => {
    stubFetch(502, JSON.stringify({ detail: "The planner is unavailable." }));
    const error = await editBrief("r1", brief).catch((e: unknown) => e);
    expect((error as ApiError).status).toBe(502);
    expect((error as ApiError).message).toBe("The planner is unavailable.");
  });
});
