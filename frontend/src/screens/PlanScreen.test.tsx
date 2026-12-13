import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, approveRun, updatePlan } from "../api/client";
import type { RunOut } from "../api/types";
import type { RunContext } from "../layout/runContext";
import {
  DRAFT_FIRST_REASON,
  SKIP_DRAFT_REASON,
  makeForecast,
  makeRun,
  makeShots,
} from "../test/fixtures";
import { PlanScreen } from "./PlanScreen";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  updatePlan: vi.fn(),
  approveRun: vi.fn(),
}));

const updatePlanMock = vi.mocked(updatePlan);
const approveRunMock = vi.mocked(approveRun);

function plannedRun(overrides: Partial<RunOut> = {}): RunOut {
  return makeRun({ forecast: makeForecast(), shots: makeShots(), ...overrides });
}

/** Renders the Plan screen with the context RunLayout would give it. */
function renderPlan(run: RunOut, context: Partial<RunContext> = {}) {
  const value: RunContext = {
    run,
    refresh: vi.fn(async () => {}),
    monthlyCredits: undefined,
    setMonthlyCredits: vi.fn(),
    ...context,
  };
  render(
    <MemoryRouter initialEntries={[`/runs/${run.id}/plan`]}>
      <Routes>
        <Route path="/runs/:id" element={<Outlet context={value} />}>
          <Route path="plan" element={<PlanScreen />} />
          <Route path="drafts" element={<p>drafts screen</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
  return value;
}

describe("PlanScreen", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("lists each shot with its draft decision and reason verbatim", () => {
    renderPlan(plannedRun());
    const rows = screen.getAllByRole("row", { name: /^Shot [0-9]/ });
    expect(rows).toHaveLength(3);
    expect(within(rows[1]).getByText("wan-3.0")).toBeInTheDocument();
    expect(within(rows[1]).getByText(DRAFT_FIRST_REASON)).toBeInTheDocument();
    expect(within(rows[0]).getByText(SKIP_DRAFT_REASON)).toBeInTheDocument();
    expect(screen.getByText(/expected re-rolls/i)).toHaveTextContent("0.50");
    expect(screen.getByText(/expected re-rolls/i)).toHaveTextContent("assumption");
    expect(screen.getByRole("row", { name: /^Total/ })).toHaveTextContent("1,872");
  });

  it("forecast over budget requires explicit checkbox", async () => {
    const run = plannedRun({ budget: 1500 });
    approveRunMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    const context = renderPlan(run);

    const approve = screen.getByRole("button", { name: /approve/i });
    expect(approve).toBeDisabled();
    await user.click(
      screen.getByRole("checkbox", { name: "Approve anyway, the cap still applies" }),
    );
    expect(approve).toBeEnabled();

    await user.click(approve);
    expect(approveRunMock).toHaveBeenCalledWith("run-1");
    expect(context.refresh).toHaveBeenCalled();
    expect(await screen.findByText("drafts screen")).toBeInTheDocument();
  });

  it("a forecast within budget needs no checkbox", () => {
    renderPlan(plannedRun({ budget: 2500 }));
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /approve/i })).toBeEnabled();
  });

  it("budget 422 detail is shown inline", async () => {
    updatePlanMock.mockRejectedValueOnce(
      new ApiError(422, [{ msg: "Input should be greater than or equal to 1" }]),
    );
    renderPlan(plannedRun());
    const budget = screen.getByLabelText("Budget");

    fireEvent.change(budget, { target: { value: "0" } });
    fireEvent.blur(budget);

    expect(updatePlanMock).toHaveBeenCalledWith("run-1", { budget: 0 });
    const error = await screen.findByText(/Input should be greater than or equal to 1/);
    expect(budget).toHaveAttribute("aria-invalid", "true");
    expect(budget.getAttribute("aria-describedby")).toContain(error.id);
  });

  it("changing resolution calls updatePlan", async () => {
    const run = plannedRun();
    updatePlanMock.mockResolvedValueOnce({ ...run, final_resolution: "720p" });
    const user = userEvent.setup();
    const context = renderPlan(run);

    await user.selectOptions(screen.getByLabelText("Final resolution"), "720p");

    expect(updatePlanMock).toHaveBeenCalledWith("run-1", { final_resolution: "720p" });
    expect(context.refresh).toHaveBeenCalled();
  });

  it("passes the monthly credits on to be stored", () => {
    const context = renderPlan(plannedRun());
    fireEvent.change(screen.getByLabelText("Monthly credits"), { target: { value: "10000" } });
    expect(context.setMonthlyCredits).toHaveBeenLastCalledWith(10000);
  });
});
