import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { makeTally } from "../test/fixtures";
import { TallySummary } from "./TallySummary";

describe("TallySummary", () => {
  it("the tally is one line until opened", async () => {
    const user = userEvent.setup();
    render(<TallySummary tally={makeTally()} budget={2500} />);

    expect(screen.getByText("1,872 of 2,500 credits")).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: /^Budget meter/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Tally" })).not.toBeInTheDocument();
    expect(screen.queryByText("Show the math")).not.toBeInTheDocument();

    const open = screen.getByRole("button", { name: /^1,872 of 2,500 credits/ });
    expect(open).toHaveAttribute("aria-expanded", "false");
    await user.click(open);

    expect(screen.getByRole("heading", { name: "Tally" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /^Budget meter/ })).toBeInTheDocument();
    expect(open).toHaveAttribute("aria-expanded", "true");
    await user.click(open);
    expect(screen.queryByRole("heading", { name: "Tally" })).not.toBeInTheDocument();
  });

  it("reads what was spent once credits are spent", () => {
    render(<TallySummary tally={makeTally({ spent: 480 })} budget={2500} />);
    expect(screen.getByText("480 of 2,500 credits")).toBeInTheDocument();
    expect(screen.getByText("spent, details")).toBeInTheDocument();
  });
});
