import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { makeRun } from "../test/fixtures";
import { RunLayout } from "./Layouts";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("RunLayout", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("offers Try again after losing contact, and it reads the run again", async () => {
    const answers = [
      jsonResponse(makeRun({ status: "DRAFTING" })),
      jsonResponse({ detail: "Backend restarting" }, 503),
      jsonResponse(makeRun({ status: "DRAFTS_READY" })),
    ];
    const fetchMock = vi.fn(async () => answers.shift()!);
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/runs/run-1/plan"]}>
        <Routes>
          <Route path="/runs/:id" element={<RunLayout />}>
            <Route path="plan" element={<p>plan screen</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    await advance(0);
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();

    await advance(1000); // the poll fails
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Lost contact with the server: Backend restarting",
    );
    expect(screen.getByText("plan screen")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await advance(0);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});
