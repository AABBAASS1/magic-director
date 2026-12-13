import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createRun } from "../api/client";
import { makeRun } from "../test/fixtures";
import { IdeaScreen } from "./IdeaScreen";

// Keep the real ApiError; only the network calls are replaced.
vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  createRun: vi.fn(),
}));

const createRunMock = vi.mocked(createRun);

function renderIdea() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route index element={<IdeaScreen />} />
        <Route path="/runs/:id/plan" element={<p>plan screen</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("IdeaScreen", () => {
  afterEach(() => {
    vi.clearAllMocks();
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
    expect(createRunMock).toHaveBeenLastCalledWith(suggestion);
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
