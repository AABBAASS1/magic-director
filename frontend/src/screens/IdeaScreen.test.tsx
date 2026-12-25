import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, createRun, getPlanning, listRuns } from "../api/client";
import { makeRun } from "../test/fixtures";
import { IdeaScreen } from "./IdeaScreen";

// Keep the real ApiError; only the network calls are replaced.
vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  createRun: vi.fn(),
  listRuns: vi.fn(),
  getPlanning: vi.fn(),
}));

const createRunMock = vi.mocked(createRun);
const listRunsMock = vi.mocked(listRuns);

function comingSoonRun(suggestion: string | null) {
  return makeRun({
    id: "run-1",
    status: "COMING_SOON",
    idea: "a documentary about bees",
    coming_soon_suggestion: suggestion,
    tally: null,
  });
}

async function askForADocumentary(suggestion: string | null = "A 30-second Short teaser: about bees") {
  createRunMock.mockResolvedValueOnce(comingSoonRun(suggestion));
  const user = userEvent.setup();
  renderIdea();
  await user.type(screen.getByLabelText("What do you want to make?"), "a documentary about bees");
  await user.click(screen.getByRole("button", { name: "Plan it" }));
  await screen.findByRole("heading", { name: "That format is coming soon" });
  return user;
}

function renderIdea() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route index element={<IdeaScreen />} />
        <Route path="/runs/:id/plan" element={<p>plan screen</p>} />
        <Route path="/runs/:id/drafts" element={<p>drafts screen</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("IdeaScreen", () => {
  beforeEach(() => {
    listRunsMock.mockResolvedValue([]);
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it("opens with the problem it solves, with no second step list", () => {
    renderIdea();
    expect(
      screen.getByRole("heading", { level: 1, name: "Stop paying for bad generations." }),
    ).toBeInTheDocument();
    // The top bar's steps are the one map of the steps.
    expect(screen.queryByRole("list", { name: "How it works" })).not.toBeInTheDocument();
  });

  it("lists recent runs with status and spend, linked to the right step", async () => {
    listRunsMock.mockResolvedValue([
      {
        id: "run-9",
        idea: "Cold-brew can ad",
        status: "DRAFTS_READY",
        budget: 2500,
        spent: 480,
        created_at: "2026-12-13T10:00:00Z",
      },
      {
        id: "run-8",
        idea: "Sneaker unboxing",
        status: "PLANNED",
        budget: 1500,
        spent: 0,
        created_at: "2026-12-12T10:00:00Z",
      },
    ]);
    renderIdea();

    const list = await screen.findByRole("list", { name: "Recent runs" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]).getByRole("link", { name: "Cold-brew can ad" })).toHaveAttribute(
      "href",
      "/runs/run-9/drafts",
    );
    expect(items[0]).toHaveTextContent("Drafts ready for review");
    expect(items[0]).toHaveTextContent("480 spent");
    expect(within(items[1]).getByRole("link", { name: "Sneaker unboxing" })).toHaveAttribute(
      "href",
      "/runs/run-8/plan",
    );
  });

  it("a finished run opens on Final, where its video plays", async () => {
    listRunsMock.mockResolvedValue([
      {
        id: "run-7",
        idea: "Finished ad",
        status: "FINAL_READY",
        budget: 2500,
        spent: 1680,
        created_at: "2026-12-11T10:00:00Z",
      },
    ]);
    renderIdea();

    expect(await screen.findByRole("link", { name: "Finished ad" })).toHaveAttribute(
      "href",
      "/runs/run-7/final",
    );
  });

  it("keeps recent runs folded away, so the idea box is the one thing on the page", async () => {
    listRunsMock.mockResolvedValue([
      {
        id: "run-9",
        idea: "Cold-brew can ad",
        status: "DRAFTS_READY",
        budget: 2500,
        spent: 480,
        created_at: "2026-12-13T10:00:00Z",
      },
    ]);
    renderIdea();
    const link = await screen.findByRole("link", { name: "Cold-brew can ad" });
    expect(link).not.toBeVisible();
    expect(link.closest("details")).not.toHaveAttribute("open");
  });

  it("shows no Recent runs section before there are any runs", async () => {
    renderIdea();
    await waitFor(() => expect(listRunsMock).toHaveBeenCalled());
    await waitFor(() =>
      expect(screen.queryByRole("heading", { name: "Recent runs" })).not.toBeInTheDocument(),
    );
    expect(screen.queryByText(/No runs yet/)).not.toBeInTheDocument();
  });

  it("an example idea fills the box", async () => {
    const user = userEvent.setup();
    renderIdea();
    const example = screen.getAllByRole("button", { name: /^Use example:/ })[0];

    await user.click(example);

    const idea = screen.getByLabelText("What do you want to make?");
    expect((idea as HTMLTextAreaElement).value.length).toBeGreaterThan(0);
    expect(example).toHaveAccessibleName(`Use example: ${(idea as HTMLTextAreaElement).value}`);
    expect(screen.getByRole("button", { name: "Plan it" })).toBeEnabled();
  });

  it("plans on Enter and adds a line on Shift+Enter, like a message box", async () => {
    const user = userEvent.setup();
    createRunMock.mockResolvedValue(makeRun({ id: "run-1", status: "PLANNED" }));
    renderIdea();
    const idea = screen.getByLabelText("What do you want to make?");
    expect(idea).toHaveAttribute("aria-keyshortcuts", "Enter");

    await user.type(idea, "a cold-brew ad{Shift>}{Enter}{/Shift}handheld");
    expect((idea as HTMLTextAreaElement).value).toBe("a cold-brew ad\nhandheld");
    expect(createRunMock).not.toHaveBeenCalled();

    await user.keyboard("{Enter}");
    expect(createRunMock).toHaveBeenCalledWith("a cold-brew ad\nhandheld", expect.stringMatching(/^[0-9a-f]{32}$/));
  });

  it("puts Plan it right under the box, before the examples", () => {
    renderIdea();
    const planIt = screen.getByRole("button", { name: "Plan it" });
    const example = screen.getAllByRole("button", { name: /^Use example:/ })[0];
    expect(planIt.compareDocumentPosition(example) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getAllByRole("button").filter((b) => b.classList.contains("button--primary"))).toHaveLength(1);
  });

  it("shows the character count only past 80% of the limit", () => {
    renderIdea();
    const idea = screen.getByLabelText("What do you want to make?");

    fireEvent.change(idea, { target: { value: "x".repeat(3200) } });
    expect(screen.queryByText(/of 4,000 characters/)).not.toBeInTheDocument();

    fireEvent.change(idea, { target: { value: "x".repeat(3201) } });
    expect(screen.getByText(/of 4,000 characters/)).toHaveTextContent("3,201 of 4,000 characters");
  });

  it("plans only once when Plan it is pressed twice", async () => {
    createRunMock.mockReturnValue(new Promise(() => {}));
    renderIdea();
    fireEvent.change(screen.getByLabelText("What do you want to make?"), {
      target: { value: "a cold-brew ad" },
    });
    const submit = screen.getByRole("button", { name: "Plan it" });

    fireEvent.click(submit);
    fireEvent.click(submit);
    fireEvent.submit(submit.closest("form")!);

    expect(createRunMock).toHaveBeenCalledTimes(1);
  });

  it("shows how far the planner is, and never goes backwards", async () => {
    vi.useFakeTimers();
    try {
      createRunMock.mockReturnValue(new Promise(() => {}));
      vi.mocked(getPlanning)
        .mockRejectedValueOnce(new ApiError(404, "not yet"))
        .mockResolvedValueOnce({ percent: 40 })
        .mockResolvedValueOnce({ percent: 35 });
      renderIdea();
      fireEvent.change(screen.getByLabelText("What do you want to make?"), {
        target: { value: "a cold-brew ad" },
      });
      expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: "Plan it" }));
      const shown = () => screen.getByRole("progressbar").getAttribute("aria-valuetext");
      expect(shown()).toBe("About 0%");
      const steps = ["About 0%", "About 40%", "About 40%"];
      for (const step of steps) {
        await act(() => vi.advanceTimersByTimeAsync(1000));
        expect(shown()).toBe(step);
      }
      // It asks about the very idea it sent.
      expect(vi.mocked(getPlanning)).toHaveBeenCalledWith(createRunMock.mock.lastCall?.[1]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("coming soon makes the suggestion the only primary action and takes focus", async () => {
    await askForADocumentary();

    expect(screen.getByRole("heading", { name: "That format is coming soon" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "Make this Short instead" })).toHaveClass(
      "button--primary",
    );
    expect(screen.getByRole("button", { name: "Plan it" })).not.toHaveClass("button--primary");
  });

  it("editing the idea clears the coming-soon suggestion", async () => {
    const user = await askForADocumentary();

    await user.type(screen.getByLabelText("What do you want to make?"), " teaser");

    expect(screen.queryByText(/coming soon/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Plan it" })).toHaveClass("button--primary");
  });

  it("says what to do when no suggestion came back", async () => {
    await askForADocumentary(null);

    expect(
      screen.getByText("No Short suggestion came back; edit the idea and plan it again."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Make this Short instead" })).not.toBeInTheDocument();
  });

  it("submit disabled for whitespace", async () => {
    const user = userEvent.setup();
    renderIdea();
    const submit = screen.getByRole("button", { name: "Plan it" });
    const idea = screen.getByLabelText("What do you want to make?");

    expect(submit).toBeDisabled();
    await user.type(idea, "   ");
    expect(submit).toBeDisabled();
    await user.type(idea, "a cold-brew ad");
    expect(submit).toBeEnabled();
  });

  it("coming soon shows suggestion and retries with it", async () => {
    const suggestion = "A 30-second Short teaser: a documentary about bees";
    createRunMock
      .mockResolvedValueOnce(
        makeRun({
          id: "run-1",
          status: "COMING_SOON",
          idea: "a documentary about bees",
          coming_soon_suggestion: suggestion,
          tally: null,
        }),
      )
      .mockResolvedValueOnce(makeRun({ id: "run-2", idea: suggestion }));
    const user = userEvent.setup();
    renderIdea();

    await user.type(screen.getByLabelText("What do you want to make?"), "a documentary about bees");
    await user.click(screen.getByRole("button", { name: "Plan it" }));

    expect(await screen.findByText(/coming soon/i)).toBeInTheDocument();
    expect(screen.getByText(suggestion)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Make this Short instead" }));
    expect(createRunMock).toHaveBeenLastCalledWith(suggestion, expect.any(String));
    expect(await screen.findByText("plan screen")).toBeInTheDocument();
  });

  it("shows the server's message when planning fails", async () => {
    const { ApiError } = await import("../api/client");
    createRunMock.mockRejectedValueOnce(new ApiError(422, "Idea is too long"));
    const user = userEvent.setup();
    renderIdea();

    await user.type(screen.getByLabelText("What do you want to make?"), "x");
    await user.click(screen.getByRole("button", { name: "Plan it" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Idea is too long");
  });
});
