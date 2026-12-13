// Thin wrappers over the /api routes. Every call goes through request(), so a non-2xx
// answer always surfaces as one error type the screens can show.
import type { ApproveShown, Health, PlanSettings, RunOut, RunSummary } from "./types";

/** A non-2xx response. `message` is the server's detail, ready to show to the user. */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown) {
    super(detailMessage(status, detail));
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/**
 * FastAPI sends either a string detail (our domain errors) or a list of validation
 * errors (422 from pydantic). Both become one readable sentence.
 */
function detailMessage(status: number, detail: unknown): string {
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : ""))
      .filter(Boolean);
    if (messages.length > 0) return messages.join("; ");
  }
  return `The server answered ${status}. Try again; if it keeps failing, check the backend log.`;
}

/** Exported for tests; screens use the named calls below. */
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  // Start from the caller's headers so none are lost; every body we send is JSON.
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  const response = await fetch(path, { ...init, headers });
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
    throw new ApiError(response.status, detail);
  }
  return body as T;
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

const runPath = (id: string) => `/api/runs/${encodeURIComponent(id)}`;

export function getHealth(): Promise<Health> {
  return request<Health>("/api/health");
}

export function createRun(idea: string, preset?: string): Promise<RunOut> {
  return post<RunOut>("/api/runs", preset === undefined ? { idea } : { idea, preset });
}

/** The newest runs first (the backend allows 1 to 50; it defaults to 10). */
export function listRuns(limit = 10): Promise<RunSummary[]> {
  return request<RunSummary[]>(`/api/runs?limit=${limit}`);
}

export function getRun(id: string): Promise<RunOut> {
  return request<RunOut>(runPath(id));
}

export function updatePlan(id: string, settings: PlanSettings): Promise<RunOut> {
  return request<RunOut>(`${runPath(id)}/plan`, {
    method: "PATCH",
    body: JSON.stringify(settings),
  });
}

/**
 * The budget and forecast total on screen go with the click. If the plan changed since
 * (another tab, a slow save), the backend answers 409 instead of starting a run nobody saw.
 */
export function approveRun(id: string, shown: ApproveShown): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/approve`, shown);
}

export function approveShot(id: string, shotId: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/shots/${encodeURIComponent(shotId)}/approve`);
}

export function rejectShot(id: string, shotId: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/shots/${encodeURIComponent(shotId)}/reject`);
}

/** `confirm` must be true: the backend refuses to raise a budget without explicit consent. */
export function raiseBudget(id: string, budget: number, confirm: boolean): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/budget`, { budget, confirm });
}

export function finalizeRun(id: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/finalize`);
}

/** The download link for the finished MP4 (served only once the run is FINAL_READY). */
export function videoUrl(id: string): string {
  return `${runPath(id)}/video`;
}
