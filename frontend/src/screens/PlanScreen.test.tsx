import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, approveRun, createRun, editBrief, updatePlan, uploadAnchor } from "../api/client";
import type { RunOut } from "../api/types";
import type { RunContext } from "../layout/runContext";
import {
  DRAFTS_FORMULA,
  DRAFT_FIRST_REASON,
  FINALS_FORMULA,
  REROLLS_FORMULA,
  SKIP_DRAFT_REASON,
  TOTAL_FORMULA,
  makeBrief,
  makeForecast,
  makeRun,
  makeShots,
} from "../test/fixtures";
import { PlanScreen } from "./PlanScreen";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  updatePlan: vi.fn(),
  approveRun: vi.fn(),
  createRun: vi.fn(),
  editBrief: vi.fn(),
  uploadAnchor: vi.fn(),
}));
const editBriefMock = vi.mocked(editBrief);
const uploadAnchorMock = vi.mocked(uploadAnchor);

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
  const tree = (ctx: RunContext) => (
    <MemoryRouter initialEntries={[`/runs/${run.id}/plan`]}>
      <Routes>
        <Route path="/runs/:id" element={<Outlet context={ctx} />}>
          <Route path="plan" element={<PlanScreen />} />
          <Route path="drafts" element={<p>drafts screen</p>} />
        </Route>
        <Route path="/runs/run-2/plan" element={<p>new plan</p>} />
      </Routes>
    </MemoryRouter>
  );
  const { rerender } = render(tree(value));
  /** Show the screen again with a newer run, as RunLayout does after a refresh. */
  const showRun = (next: RunOut) => rerender(tree({ ...value, run: next }));
  return Object.assign(value, { showRun });
}

const APPROVE = /^Approve, (up to )?[0-9,]+ credits$/;

describe("PlanScreen", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("lists each shot with its model and draft decision", () => {
    renderPlan(plannedRun());
    const rows = screen.getAllByRole("row", { name: /^Shot [0-9]/ });
    expect(rows).toHaveLength(3);
    expect(within(rows[1]).getByText("wan-3.0")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Draft first")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Full quality, draft skipped")).toBeInTheDocument();
  });

  it("keeps settings, shots, prompts and the math behind one Details, closed by default", () => {
    const run = plannedRun();
    renderPlan(run);

    expect(screen.getAllByText("Details")).toHaveLength(1);
    expect(screen.getByText("Details").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByText(DRAFT_FIRST_REASON)).not.toBeVisible();
    expect(screen.getByText(TOTAL_FORMULA)).not.toBeVisible();
    expect(screen.getByText(run.shots[0].prompt)).not.toBeVisible();
    expect(screen.getByRole("heading", { name: "Shots" })).not.toBeVisible();
    expect(screen.getByLabelText("Budget")).not.toBeVisible();
    expect(screen.queryByText("Show the math")).not.toBeInTheDocument();
  });

  it("the brief and Approve are all that is open: the total stands beside the button once", () => {
    renderPlan(plannedRun({ brief: makeBrief() }));
    const bar = screen.getByRole("region", { name: "Decision" });
    expect(within(bar).getByRole("button", { name: APPROVE })).toBeVisible();
    expect(within(bar).getAllByText("1,872")).toHaveLength(1);
    expect(bar).not.toHaveTextContent(/of 2,500 budget/);
  });

  it("Raise the budget opens Details and moves to the budget field", async () => {
    const user = userEvent.setup();
    renderPlan(plannedRun({ budget: 1500 }));
    await user.click(screen.getByRole("link", { name: "Raise the budget" }));
    expect(screen.getByText("Details").closest("details")).toHaveAttribute("open");
    await waitFor(() => expect(screen.getByLabelText("Budget")).toHaveFocus());
  });

  it("Show the math reveals each shot's draft reason and the forecast, verbatim", async () => {
    const user = userEvent.setup();
    renderPlan(plannedRun());

    await user.click(screen.getByText("Details"));

    expect(screen.getByText(DRAFT_FIRST_REASON)).toBeVisible();
    expect(screen.getByText(DRAFT_FIRST_REASON).closest("li")).toHaveTextContent(/^Shot 2/);
    expect(screen.getAllByText(SKIP_DRAFT_REASON)[0]).toBeVisible();
    expect(screen.getByText(/expected re-rolls/i)).toHaveTextContent("0.50");
    expect(screen.getByText(/expected re-rolls/i)).toHaveTextContent("assumption");
    expect(screen.getByRole("row", { name: /^Total total =/ })).toHaveTextContent("1,872");
  });

  it("keeps the prompts one level deeper too", async () => {
    const user = userEvent.setup();
    const run = plannedRun();
    renderPlan(run);
    const prompt = run.shots[0].prompt;

    expect(screen.getByText(prompt)).not.toBeVisible();
    await user.click(screen.getByText("Details"));
    expect(screen.getByText(prompt)).toBeVisible();
  });

  it("has one primary action: Approve", () => {
    renderPlan(plannedRun());
    const primaries = screen
      .getAllByRole("button")
      .filter((button) => button.classList.contains("button--primary"));
    expect(primaries).toHaveLength(1);
    expect(primaries[0]).toHaveAccessibleName(APPROVE);
  });

  it("forecast over budget requires explicit checkbox", async () => {
    const run = plannedRun({ budget: 1500 });
    approveRunMock.mockResolvedValueOnce({ ...run, status: "DRAFTING" });
    const user = userEvent.setup();
    const context = renderPlan(run);

    const approve = screen.getByRole("button", { name: APPROVE });
    expect(approve).toBeDisabled();
    await user.click(
      screen.getByRole("checkbox", { name: "Approve anyway, the cap still applies" }),
    );
    expect(approve).toBeEnabled();

    await user.click(approve);
    // The numbers on screen go with the click; the backend refuses if they are stale.
    expect(approveRunMock).toHaveBeenCalledWith("run-1", { budget: 1500, forecast_total: 1872 });
    expect(context.refresh).toHaveBeenCalled();
    expect(await screen.findByText("drafts screen")).toBeInTheDocument();
  });

  it("a forecast within budget needs no checkbox", () => {
    renderPlan(plannedRun({ budget: 2500 }));
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: APPROVE })).toBeEnabled();
  });

  it("budget 422 detail is shown inline", async () => {
    updatePlanMock.mockRejectedValueOnce(
      new ApiError(422, "Budget 100 is below the 192 credits already committed"),
    );
    renderPlan(plannedRun());
    const budget = screen.getByLabelText("Budget");

    fireEvent.change(budget, { target: { value: "100" } });
    fireEvent.blur(budget);

    expect(updatePlanMock).toHaveBeenCalledWith("run-1", { budget: 100 });
    // A detail this screen has no plainer words for is shown as the server sent it.
    const error = await screen.findByText(/Budget 100 is below the 192 credits already committed/);
    expect(budget).toHaveAttribute("aria-invalid", "true");
    expect(budget.getAttribute("aria-describedby")).toContain(error.id);
  });

  it.each([
    ["0", "Input should be greater than or equal to 1", "The budget must be at least 1 credit."],
    ["12.5", "Input should be a valid integer", "Enter the budget as a whole number of credits."],
  ])("budget %s gets plain words, not the validator's", async (typed, detail, friendly) => {
    updatePlanMock.mockRejectedValueOnce(new ApiError(422, [{ msg: detail }]));
    renderPlan(plannedRun());
    const budget = screen.getByLabelText("Budget");

    fireEvent.change(budget, { target: { value: typed } });
    fireEvent.blur(budget);

    expect(await screen.findByText(new RegExp(friendly.replace(".", "\\.")))).toBeInTheDocument();
    expect(screen.queryByText(new RegExp(detail))).not.toBeInTheDocument();
  });

  it("keeps an invalid budget in the field and offers to reset it", async () => {
    updatePlanMock.mockRejectedValueOnce(
      new ApiError(422, [{ msg: "Input should be greater than or equal to 1" }]),
    );
    const user = userEvent.setup();
    renderPlan(plannedRun({ budget: 1500 }));
    const budget = screen.getByLabelText("Budget");

    fireEvent.change(budget, { target: { value: "0" } });
    fireEvent.blur(budget);
    const reset = await screen.findByRole("button", { name: "Reset to 1,500" });
    expect(budget).toHaveValue(0);

    await user.click(reset);
    expect(budget).toHaveValue(1500);
    expect(budget).not.toHaveAttribute("aria-invalid");
    expect(screen.queryByRole("button", { name: "Reset to 1,500" })).not.toBeInTheDocument();
  });

  it("says it is re-pricing, then shows the total before and after", async () => {
    const run = plannedRun();
    let answer: (value: RunOut) => void = () => {};
    updatePlanMock.mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const user = userEvent.setup();
    renderPlan(run);

    await user.click(screen.getByRole("radio", { name: "480p" }));
    expect(screen.getByText("Re-pricing…")).toBeInTheDocument();

    await act(async () => {
      answer({ ...run, final_resolution: "480p", forecast: makeForecast({ total: 576 }) });
    });
    expect(await screen.findByText("Total changed from 1,872 to 576")).toBeInTheDocument();
    expect(screen.getByText("Total changed from 1,872 to 576").closest("[aria-live]")).toHaveAttribute(
      "aria-live",
      "polite",
    );
  });

  it("changing resolution calls updatePlan", async () => {
    const run = plannedRun();
    updatePlanMock.mockResolvedValueOnce({ ...run, final_resolution: "720p" });
    const user = userEvent.setup();
    const context = renderPlan(run);

    await user.click(screen.getByRole("radio", { name: "720p" }));

    expect(updatePlanMock).toHaveBeenCalledWith("run-1", { final_resolution: "720p" });
    expect(context.refresh).toHaveBeenCalled();
  });

  it("shows no before and after when a save leaves the total as it was", async () => {
    const run = plannedRun();
    updatePlanMock.mockResolvedValueOnce({ ...run, budget: 3000 });
    renderPlan(run);
    const budget = screen.getByLabelText("Budget");

    fireEvent.change(budget, { target: { value: "3000" } });
    fireEvent.blur(budget);

    await waitFor(() => expect(updatePlanMock).toHaveBeenCalled());
    await waitFor(() => expect(screen.queryByText("Re-pricing…")).not.toBeInTheDocument());
    expect(screen.queryByText(/Total changed/)).not.toBeInTheDocument();
  });

  it("puts the amount on Approve and says what starts now", () => {
    renderPlan(plannedRun({ budget: 2500 }));

    expect(
      screen.getByRole("button", { name: "Approve, 1,872 credits" }),
    ).toBeInTheDocument();
    // From forecast.shots: shot 2 drafts first, shots 1 and 3 skip the draft.
    expect(screen.getByText("Clips first, 768 credits")).toBeInTheDocument();
  });

  it("says approve makes only the first frame, then waits for your OK", () => {
    renderPlan(plannedRun({ forecast: makeForecast({ anchor: 5 }) }));
    expect(
      screen.getByText("One photo first, 5 credits"),
    ).toBeInTheDocument();
  });

  it("says approve buys only the photos to pick from, and prices every picture", () => {
    renderPlan(
      plannedRun({
        forecast: makeForecast({
          anchor: 15, takes: 3, stills: 15,
          anchor_formula: "first photos = 3 × 5 = 15",
          stills_formula: "shot pictures = 3 shots × 5 = 15",
        }),
      }),
    );
    expect(screen.getByText("3 photos first, 15 credits")).toBeInTheDocument();
    const row = screen.getByText("first photos = 3 × 5 = 15").closest("tr")!;
    expect(row).toHaveTextContent("shot pictures = 3 shots × 5 = 15");
    expect(row.querySelector("td")).toHaveTextContent("30");
  });

  it("with your own photo, the shot pictures come first", () => {
    renderPlan(
      plannedRun({
        forecast: makeForecast({ anchor: 0, stills: 15 }),
        anchor_source: "uploaded",
        anchor_url: "/api/media/run-1/anchor.png",
      }),
    );
    expect(screen.getByText("Shot pictures first, 15 credits")).toBeInTheDocument();
  });

  it("with your own photo, approve starts the clips straight away", () => {
    renderPlan(
      plannedRun({
        forecast: makeForecast({ anchor: 0 }),
        anchor_source: "uploaded",
        anchor_url: "/api/media/run-1/anchor.png",
      }),
    );
    expect(screen.getByText("Clips first, 768 credits")).toBeInTheDocument();
  });

  it("puts the decision (Approve) before the shot table", () => {
    renderPlan(plannedRun({ budget: 2500 }));
    const approve = screen.getByRole("button", { name: APPROVE });
    const shotsHeading = screen.getByRole("heading", { name: "Shots" });

    expect(
      approve.compareDocumentPosition(shotsHeading) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("keeps the forecast's baseline with the math in Details", () => {
    renderPlan(plannedRun({ budget: 2500 }));
    const baseline = screen.getByText(/^Without drafts/);
    expect(baseline).toHaveTextContent("Without drafts 1,944");
    expect(baseline).not.toBeVisible();
  });

  it("shows a dash, never 'skipped', for a shot with no draft cost", () => {
    const forecast = makeForecast();
    // Shot 3 has no forecast entry at all.
    renderPlan(plannedRun({ forecast: { ...forecast, shots: forecast.shots.slice(0, 2) } }));
    const rows = screen.getAllByRole("row", { name: /^Shot [0-9]/ });

    expect(within(rows[0]).getByTestId("draft-cost")).toHaveTextContent("—");
    expect(within(rows[1]).getByTestId("draft-cost")).toHaveTextContent("192");
    expect(within(rows[2]).getByTestId("draft-cost")).toHaveTextContent("—");
    expect(within(rows[2]).getByTestId("full-cost")).toHaveTextContent("—");
    expect(screen.queryByText("skipped")).not.toBeInTheDocument();
  });

  it("over budget, Approve names the cap it will stop at, not the forecast", () => {
    renderPlan(plannedRun({ budget: 1500 }));

    expect(
      screen.getByRole("button", { name: "Approve, up to 1,500 credits" }),
    ).toBeInTheDocument();
  });

  it("announces an over-budget forecast and ties it to Approve", () => {
    renderPlan(plannedRun({ budget: 1500 }));
    const panel = screen.getByText(/Approve anyway, the cap still applies/).closest("[aria-live]");
    expect(panel).toHaveAttribute("aria-live", "polite");

    const approve = screen.getByRole("button", { name: APPROVE });
    expect(approve.getAttribute("aria-describedby")).toContain(panel!.id);
    // Not colour alone: the budget figure says it in words.
    const bar = screen.getByRole("region", { name: "Decision" });
    expect(within(bar).getByText("Over budget")).toBeInTheDocument();
  });

  it("clears the consent tick when the budget or the forecast changes", async () => {
    const run = plannedRun({ budget: 1500 });
    const user = userEvent.setup();
    const context = renderPlan(run);
    await user.click(screen.getByRole("checkbox", { name: "Approve anyway, the cap still applies" }));
    expect(screen.getByRole("button", { name: APPROVE })).toBeEnabled();

    context.showRun({ ...run, budget: 1600 });
    expect(screen.getByRole("checkbox", { name: "Approve anyway, the cap still applies" })).not.toBeChecked();
    expect(screen.getByRole("button", { name: APPROVE })).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: "Approve anyway, the cap still applies" }));
    context.showRun({ ...run, budget: 1600, forecast: makeForecast({ total: 1900 }) });
    expect(screen.getByRole("button", { name: APPROVE })).toBeDisabled();
  });

  it("approves only once when Approve is pressed twice", async () => {
    const run = plannedRun();
    approveRunMock.mockReturnValue(new Promise(() => {}));
    renderPlan(run);
    const approve = screen.getByRole("button", { name: APPROVE });

    fireEvent.click(approve);
    fireEvent.click(approve);
    fireEvent.submit(approve.closest("form")!);

    expect(approveRunMock).toHaveBeenCalledTimes(1);
  });

  it("reloads the run when the approved numbers were stale", async () => {
    const user = userEvent.setup();
    approveRunMock.mockRejectedValueOnce(
      new ApiError(409, "The plan changed. Check the new numbers and approve again."),
    );
    const ctx = renderPlan(plannedRun());

    await user.click(screen.getByRole("button", { name: APPROVE }));

    expect(await screen.findByText(/The plan was not approved/)).toBeInTheDocument();
    expect(ctx.refresh).toHaveBeenCalled();
  });

  it("shows the total length and defines re-rolls in plain words", () => {
    renderPlan(plannedRun());

    expect(screen.getByRole("row", { name: /^Total length/ })).toHaveTextContent("12 s");
    expect(
      screen.getByText(
        "A re-roll is a shot rendered again because it missed: at draft price if it was drafted, at full price if not.",
      ),
    ).toBeInTheDocument();
  });

  it("shows every forecast figure's formula verbatim, from the backend", async () => {
    renderPlan(plannedRun());
    await userEvent.setup().click(screen.getByText("Details"));
    const table = screen.getByRole("table", { name: /Forecast at 1080p/ });

    for (const formula of [DRAFTS_FORMULA, REROLLS_FORMULA, FINALS_FORMULA, TOTAL_FORMULA]) {
      expect(within(table).getByText(formula)).toBeInTheDocument();
    }
  });

  it("explains an invalid monthly credits value inline", () => {
    const context = renderPlan(plannedRun());
    const monthly = screen.getByLabelText("Monthly credits");

    fireEvent.change(monthly, { target: { value: "-5" } });

    expect(screen.getByText(/whole number of credits above 0/)).toBeInTheDocument();
    expect(monthly).toHaveAttribute("aria-invalid", "true");
    expect(context.setMonthlyCredits).not.toHaveBeenCalled();
  });

  it("passes the monthly credits on to be stored", () => {
    const context = renderPlan(plannedRun());
    fireEvent.change(screen.getByLabelText("Monthly credits"), { target: { value: "10000" } });
    expect(context.setMonthlyCredits).toHaveBeenLastCalledWith(10000);
  });

  it("offers the resolution as a segmented control, the run's choice selected", () => {
    renderPlan(plannedRun());
    const group = screen.getByRole("radiogroup", { name: "Final resolution" });
    const options = within(group).getAllByRole("radio");

    expect(options.map((option) => option.getAttribute("value"))).toEqual(["480p", "720p", "1080p"]);
    expect(within(group).getByRole("radio", { name: "1080p" })).toBeChecked();
    expect(within(group).getByRole("radio", { name: "480p" })).not.toBeChecked();
  });

  it("locks the segmented control once the plan is approved", async () => {
    renderPlan(plannedRun({ status: "DRAFTING" }));
    for (const option of screen.getAllByRole("radio")) expect(option).toBeDisabled();
    await userEvent.setup().click(screen.getByRole("radio", { name: "720p" }));
    expect(updatePlanMock).not.toHaveBeenCalled();
  });

  it("draws each shot's draft and full-quality cost, with the figures as its text", () => {
    renderPlan(plannedRun());
    expect(
      screen.getByRole("img", {
        name:
          "Cost per shot: shot 1: no draft, full quality 288; shot 2: draft 192, full quality 720; " +
          "shot 3: no draft, full quality 288",
      }),
    ).toBeInTheDocument();
  });

  it("shows the brief first, as what the video must show", () => {
    renderPlan(plannedRun({ brief: makeBrief() }));
    const heading = screen.getByRole("heading", { name: "Must show" });
    const approve = screen.getByRole("button", { name: APPROVE });
    expect(heading.compareDocumentPosition(approve) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("saves an edited brief and shows the new price", async () => {
    const user = userEvent.setup();
    const run = plannedRun({ brief: makeBrief() });
    editBriefMock.mockResolvedValue(
      plannedRun({ brief: makeBrief(), forecast: makeForecast({ total: 1500 }) }),
    );
    const view = renderPlan(run);

    await user.click(screen.getByRole("button", { name: "Remove The glowing seed" }));
    await user.click(screen.getByRole("button", { name: "Save brief" }));

    expect(editBriefMock).toHaveBeenCalledWith(
      "run-1",
      expect.objectContaining({ must_show: [{ id: "m1", text: "The lighthouse at night" }] }),
    );
    expect(view.refresh).toHaveBeenCalled();
    expect(await screen.findByText(/Total changed from 1,872 to 1,500/)).toBeInTheDocument();
  });

  it.each([409, 502])("a %i on Save brief re-reads the run and keeps the message", async (status) => {
    const user = userEvent.setup();
    editBriefMock.mockRejectedValueOnce(new ApiError(status, "The plan changed."));
    const view = renderPlan(plannedRun({ brief: makeBrief() }));

    await user.click(screen.getByRole("button", { name: "Remove The glowing seed" }));
    await user.click(screen.getByRole("button", { name: "Save brief" }));

    expect(await screen.findByText(/The plan changed/)).toBeInTheDocument();
    expect(view.refresh).toHaveBeenCalled();
  });

  it.each([409, 502])("a %i on the photo upload re-reads the run", async (status) => {
    const user = userEvent.setup();
    uploadAnchorMock.mockRejectedValueOnce(new ApiError(status, "Not now."));
    const view = renderPlan(plannedRun({ brief: makeBrief() }));

    await user.upload(
      screen.getByLabelText("Start from my own photo"),
      new File([new Uint8Array(10)], "me.png", { type: "image/png" }),
    );

    expect(await screen.findByText(/Not now/)).toBeInTheDocument();
    expect(view.refresh).toHaveBeenCalled();
  });

  it("one Details per screen", () => {
    renderPlan(plannedRun({ brief: makeBrief() }));
    expect(screen.getAllByText("Details")).toHaveLength(1);
  });

  it("offers an upload of your own photo for the anchor while planned, not after", () => {
    renderPlan(plannedRun({ brief: makeBrief() }));
    expect(screen.getByLabelText("Start from my own photo")).toBeInTheDocument();
  });

  it("locks the brief once approved", () => {
    renderPlan(plannedRun({ brief: makeBrief(), status: "DRAFTING" }));
    expect(screen.queryByRole("button", { name: "Save brief" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Start from my own photo")).not.toBeInTheDocument();
  });
});

describe("a run the planner could not plan", () => {
  const reason =
    "OpenRouter didn't accept the API key. Check OPENROUTER_API_KEY in .env.";
  const failedPlan = makeRun({
    status: "FAILED",
    idea: "an ad for my tea company",
    forecast: null,
    tally: null,
    shots: [],
    failure_reason: reason,
  });

  it("says why, in the backend's words, and keeps the idea ready to try again", () => {
    renderPlan(failedPlan);
    expect(screen.getByRole("heading", { level: 1, name: "The plan didn't work" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(reason);
    expect(screen.getByLabelText("What do you want to make?")).toHaveValue("an ad for my tea company");
    expect(screen.queryByRole("list", { name: "Example ideas" })).not.toBeInTheDocument();
  });

  it("Try again plans the same idea as a new run and opens it", async () => {
    vi.mocked(createRun).mockResolvedValue(makeRun({ id: "run-2" }));
    renderPlan(failedPlan);
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
    expect(createRun).toHaveBeenCalledWith("an ad for my tea company", expect.any(String));
    expect(await screen.findByText("new plan")).toBeInTheDocument();
  });

  it("is ready again when the next run fails too", async () => {
    vi.mocked(createRun).mockReturnValue(new Promise(() => {}));
    const { showRun } = renderPlan(failedPlan);
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("button", { name: "Planning…" })).toBeDisabled();
    showRun({ ...failedPlan, id: "run-3" });
    expect(screen.getByRole("button", { name: "Try again" })).toBeEnabled();
  });
});
