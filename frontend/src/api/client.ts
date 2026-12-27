// Thin wrappers over the /api routes. Every call goes through request(), so a non-2xx
// answer always surfaces as one error type the screens can show.
import type {
  ApproveShown,
  Brief,
  ConfirmEdit,
  Health,
  PlanSettings,
  PromptChangeOut,
  RunOut,
  RunSummary,
} from "./types";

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
  // Start from the caller's headers so none are lost. A string body is our JSON; a
  // FormData body (an upload) must get no content type, so the browser adds the boundary.
  const headers = new Headers(init.headers);
  if (typeof init.body === "string" && !headers.has("content-type")) {
    headers.set("content-type", "application/json");
  }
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

/** `id` (from newRunId) lets the screen ask getPlanning about this idea while it waits. */
export function createRun(idea: string, id?: string): Promise<RunOut> {
  return post<RunOut>("/api/runs", id === undefined ? { idea } : { idea, id });
}

/** 32 hex digits. Not crypto.randomUUID: that is missing when the app is opened over a LAN address. */
export function newRunId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** How far the planner is with an idea still being planned; 404 before and after that. */
export function getPlanning(id: string): Promise<{ percent: number }> {
  return request<{ percent: number }>(`${runPath(id)}/planning`);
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

/** Replace the brief before approval; the backend remakes the plan and forecast from it. */
export function editBrief(id: string, brief: Brief): Promise<RunOut> {
  return request<RunOut>(`${runPath(id)}/brief`, { method: "PUT", body: JSON.stringify(brief) });
}

/** The user's own PNG/JPEG becomes the anchor (free). The multipart field is "file". */
export function uploadAnchor(id: string, file: File): Promise<RunOut> {
  const form = new FormData();
  form.append("file", file);
  return request<RunOut>(`${runPath(id)}/anchor`, { method: "POST", body: form });
}

/** One more generated anchor, allowed once before the first draft starts. */
export function regenerateAnchor(id: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/anchor/regenerate`);
}

/** The user picked the look: only now is anything made from it. */
export function acceptAnchor(id: string, takeId?: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/anchor/accept`, takeId === undefined ? undefined : { take_id: takeId });
}

/** The user likes the shot pictures: only now is video bought. */
export function acceptPreviews(id: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/previews/accept`);
}

/** Make one shot's picture again. */
export function redoStill(id: string, shotId: string): Promise<RunOut> {
  return post<RunOut>(`${shotPath(id, shotId)}/still`);
}

const shotPath = (id: string, shotId: string) => `${runPath(id)}/shots/${encodeURIComponent(shotId)}`;

/** One LLM call, zero credits: proposes a rewrite of this shot's prompt. */
export function proposeFeedback(id: string, shotId: string, feedback: string): Promise<PromptChangeOut> {
  return post<PromptChangeOut>(`${shotPath(id, shotId)}/feedback`, { feedback });
}

/** `quote` is the re-roll price the user was shown; a changed price answers 409. */
export function confirmFeedback(
  id: string,
  shotId: string,
  changeId: string,
  quote: number,
): Promise<RunOut> {
  return post<RunOut>(`${shotPath(id, shotId)}/feedback/${encodeURIComponent(changeId)}/confirm`, {
    quote,
  });
}

/** The backend answers 204 with no body. */
export async function cancelFeedback(id: string, shotId: string, changeId: string): Promise<void> {
  await post<null>(`${shotPath(id, shotId)}/feedback/${encodeURIComponent(changeId)}/cancel`);
}

const editPath = (id: string, editId: string) => `${runPath(id)}/edits/${encodeURIComponent(editId)}`;

/** One LLM call: a look is applied at once, a remake comes back as a priced proposal. */
export function requestEdit(
  id: string,
  text: string,
  shotId: string | null,
  onScreen: string | null,
): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/edits`, { request: text, shot_id: shotId, on_screen: onScreen });
}

/** Takes a shot out of the finished video. Free, and the version with it stays. */
export function removeShot(id: string, shotId: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/shots/${encodeURIComponent(shotId)}/remove`);
}

/** Buys the remake at the price, cap and prompts the user saw; a changed price answers 409. */
export function confirmEdit(id: string, editId: string, shown: ConfirmEdit): Promise<RunOut> {
  return post<RunOut>(`${editPath(id, editId)}/confirm`, shown);
}

/** Looks at the account again, e.g. after buying credits. Free. */
export function checkBalance(id: string, editId: string): Promise<RunOut> {
  return post<RunOut>(`${editPath(id, editId)}/balance`);
}

export function cancelEdit(id: string, editId: string): Promise<RunOut> {
  return post<RunOut>(`${editPath(id, editId)}/cancel`);
}

/** Go back (or forward) to a kept version of the finished video. */
export function takeCut(id: string, cutId: string): Promise<RunOut> {
  return post<RunOut>(`${runPath(id)}/cuts/${encodeURIComponent(cutId)}/use`);
}

/** The download link for the finished MP4 (served only once the run is FINAL_READY). */
export function videoUrl(id: string): string {
  return `${runPath(id)}/video`;
}
