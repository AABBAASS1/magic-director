import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { makeRun } from "../test/fixtures";
import { IdeaLayout, RunLayout } from "./Layouts";
import { Shell } from "./Shell";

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

  function openFailedPlan(step: string) {
    const run = makeRun({ status: "FAILED", forecast: null, tally: null, shots: [] });
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(run)));
    render(
      <MemoryRouter initialEntries={[`/runs/run-1/${step}`]}>
        <Routes>
          <Route path="/runs/:id" element={<RunLayout />}>
            <Route path="plan" element={<p>plan screen</p>} />
            <Route path="drafts" element={<p>drafts screen</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    return advance(0);
  }

  it("a failed plan's tally is one figure, and nothing floats above the screen", async () => {
    await openFailedPlan("plan");
    expect(screen.getByRole("complementary", { name: "Credits tally" })).toHaveTextContent(
      /^0 credits spent$/,
    );
    expect(screen.queryByRole("link", { name: "Start a new run" })).not.toBeInTheDocument();
  });

  it("a failed plan opens on Plan from any link, since it has no drafts", async () => {
    await openFailedPlan("drafts");
    expect(screen.getByText("plan screen")).toBeInTheDocument();
  });

  it("an unknown run says it doesn't exist and links to the recent runs", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ detail: "Run not found" }, 404)),
    );
    render(
      <MemoryRouter initialEntries={["/runs/nope/plan"]}>
        <Routes>
          <Route path="/runs/:id" element={<RunLayout />}>
            <Route path="plan" element={<p>plan screen</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    await advance(0);

    expect(screen.getByText("This run doesn't exist or was deleted.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See your recent runs" })).toHaveAttribute(
      "href",
      "/#recent",
    );
  });
});

describe("Shell and IdeaLayout", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function renderIdeaPage() {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ status: "ok", demo_mode: true, default_budget: 2500 })),
    );
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route element={<Shell />}>
            <Route element={<IdeaLayout />}>
              <Route index element={<p>idea screen</p>} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>,
    );
  }

  it("the top bar says what demo means, in words", async () => {
    renderIdeaPage();
    const about = (await screen.findByText(", nothing is charged")).closest("p");
    expect(about).toHaveTextContent("Concept for Magic Hour · demo, nothing is charged");
  });

  it("with a real planner key only the videos are called a demo", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse({ status: "ok", demo_mode: true, real_planner: true, default_budget: 2500 }),
      ),
    );
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route element={<Shell />}>
            <Route element={<IdeaLayout />}>
              <Route index element={<p>idea screen</p>} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    const about = (await screen.findByText(", nothing is charged")).closest("p");
    expect(about).toHaveTextContent("Concept for Magic Hour · demo videos, nothing is charged");
  });

  it("says when credits are real", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse({ status: "ok", demo_mode: false, default_budget: 500 })),
    );
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<p>idea screen</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText(/real credits/)).toHaveTextContent(
      "Concept for Magic Hour · real credits",
    );
  });

  it("test_concept_label_in_top_bar: says it is a concept for Magic Hour, claims nothing official", () => {
    renderIdeaPage();
    const label = screen.getByText("Concept for Magic Hour");
    expect(label.closest("header.topbar")).not.toBeNull();
    // No Magic Hour logo, or any other image.
    expect(document.querySelector("header.topbar img, header.topbar svg")).toBeNull();
  });

  it("keeps the front door to one task: no tally rail until a run exists", () => {
    renderIdeaPage();
    expect(screen.getByRole("main")).toHaveClass("workspace__main");
    expect(screen.queryByRole("complementary", { name: "Credits tally" })).not.toBeInTheDocument();
  });

  it("offers a skip link to the work area", () => {
    renderIdeaPage();
    const skip = screen.getByRole("link", { name: "Skip to work area" });
    expect(skip).toHaveAttribute("href", "#work");
    expect(document.getElementById("work")).toBe(screen.getByRole("main"));
  });

  it("the step nav shows progress: done steps, the run's step now, later ones quiet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/health")
          ? jsonResponse({ status: "ok", demo_mode: true, default_budget: 2500 })
          : jsonResponse(makeRun({ status: "DRAFTS_READY" })),
      ),
    );
    render(
      <MemoryRouter initialEntries={["/runs/run-1/plan"]}>
        <Routes>
          <Route element={<Shell />}>
            <Route path="runs/:id" element={<RunLayout />}>
              <Route path="plan" element={<p>plan screen</p>} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    const nav = screen.getByRole("navigation", { name: "Run steps" });
    const drafts = await within(nav).findByRole("link", { name: "Drafts, now" });
    expect(drafts).toHaveClass("steps__item--current");
    const plan = within(nav).getByRole("link", { name: "Plan, done" });
    expect(plan).toHaveAttribute("aria-current", "page");
    expect(plan).toHaveClass("steps__item--done");
    expect(within(nav).getByRole("link", { name: "Final" })).toHaveClass("steps__item--upcoming");
  });

  it("says what is happening to screen readers and offers the run's step from elsewhere", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/health")
          ? jsonResponse({ status: "ok", demo_mode: true, default_budget: 2500 })
          : jsonResponse(makeRun({ status: "DRAFTS_READY" })),
      ),
    );
    render(
      <MemoryRouter initialEntries={["/runs/run-1/plan"]}>
        <Routes>
          <Route element={<Shell />}>
            <Route path="runs/:id" element={<RunLayout />}>
              <Route path="plan" element={<p>plan screen</p>} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    // No Now/Next bar: the status is spoken, and the step where the work is is one link away.
    const status = await screen.findByText(/^Waiting for you/);
    expect(status).toHaveAttribute("aria-live", "polite");
    expect(status).toHaveClass("visually-hidden");
    expect(screen.queryByRole("region", { name: "Now and next" })).not.toBeInTheDocument();
    const go = screen.getByRole("link", { name: "Go to Drafts" });
    expect(go).toHaveAttribute("href", "/runs/run-1/drafts");
    expect(go).toHaveClass("button--primary");
  });

  it("a finished run leaves no step quiet", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.includes("/health")
          ? jsonResponse({ status: "ok", demo_mode: true, default_budget: 2500 })
          : jsonResponse(makeRun({ status: "FINAL_READY" })),
      ),
    );
    render(
      <MemoryRouter initialEntries={["/runs/run-1/final"]}>
        <Routes>
          <Route element={<Shell />}>
            <Route path="runs/:id" element={<RunLayout />}>
              <Route path="final" element={<p>final screen</p>} />
            </Route>
          </Route>
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByText("final screen")).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Run steps" });
    expect(await within(nav).findByRole("link", { name: /^Final/ })).toBeInTheDocument();
    expect(nav.querySelector(".steps__item--upcoming")).toBeNull();
  });
});

describe("RunLayout tally", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("folds the tally into one line beside the work, and opens it on request", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(makeRun())),
    );
    render(
      <MemoryRouter initialEntries={["/runs/run-1/plan"]}>
        <Routes>
          <Route path="/runs/:id" element={<RunLayout />}>
            <Route path="plan" element={<p>plan screen</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    await screen.findByText("1,872 of 2,500 credits");
    const tally = screen.getByRole("complementary", { name: "Credits tally" });
    expect(within(tally).queryByText("Show the math")).not.toBeInTheDocument();
    fireEvent.click(within(tally).getByRole("button", { name: /^1,872 of 2,500 credits/ }));
    expect(within(tally).getByText("Show the math")).toBeInTheDocument();
  });
});
