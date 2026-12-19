// Renders one run step screen with the context RunLayout would give it, inside a router
// that also has the other steps as plain text, so a test can see where a screen navigates.
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Outlet, Route, Routes } from "react-router-dom";
import { vi } from "vitest";
import type { RunOut } from "../api/types";
import type { RunContext } from "../layout/runContext";

type Step = "plan" | "drafts" | "final" | "export";

export function renderStep(step: Step, screen: ReactElement, run: RunOut) {
  const context: RunContext = {
    run,
    refresh: vi.fn(async () => {}),
    monthlyCredits: undefined,
    setMonthlyCredits: vi.fn(),
  };
  const others = (["plan", "drafts", "final", "export"] as const).filter((slug) => slug !== step);
  const tree = (value: RunContext) => (
    <MemoryRouter initialEntries={[`/runs/${run.id}/${step}`]}>
      <Routes>
        <Route path="/" element={<p>idea screen</p>} />
        <Route path="/runs/:id" element={<Outlet context={value} />}>
          <Route path={step} element={screen} />
          {others.map((slug) => (
            <Route key={slug} path={slug} element={<p>{slug} screen</p>} />
          ))}
        </Route>
      </Routes>
    </MemoryRouter>
  );
  const { rerender } = render(tree(context));
  /** Show the screen again with a newer run, as RunLayout does after a refresh. */
  const showRun = (next: RunOut) => rerender(tree({ ...context, run: next }));
  return Object.assign(context, { showRun });
}
