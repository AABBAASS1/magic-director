import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import type { Brief } from "../api/types";
import { makeBrief } from "../test/fixtures";
import { BriefChecklist } from "./BriefChecklist";

describe("BriefChecklist", () => {
  it("shows the brief as a checklist", () => {
    render(<BriefChecklist brief={makeBrief()} editable onSave={vi.fn()} />);

    expect(screen.getByText("A lighthouse keeper who finds a glowing seed")).toBeInTheDocument();
    const mustShow = screen.getByRole("list", { name: "Must show" });
    expect(within(mustShow).getAllByRole("listitem")).toHaveLength(2);
    expect(within(mustShow).getByText("The glowing seed")).toBeInTheDocument();
    const avoid = screen.getByRole("list", { name: "Keep out" });
    expect(within(avoid).getByText("Any text on screen")).toBeInTheDocument();
  });

  it("cannot save a brief with no must-show item", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    render(<BriefChecklist brief={makeBrief()} editable onSave={onSave} />);

    await user.click(screen.getByRole("button", { name: "Remove The glowing seed" }));
    // Still one left: an edit is pending, saving is possible.
    expect(screen.getByRole("button", { name: "Save brief" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Remove The lighthouse at night" }));

    expect(screen.getByRole("button", { name: "Save brief" })).toBeDisabled();
    expect(screen.getByText("Add at least one thing the video must show.")).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("saves edits with ids m1.. and a1.. in order", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async (_brief: Brief) => {});
    render(<BriefChecklist brief={makeBrief()} editable onSave={onSave} />);

    await user.click(screen.getByRole("button", { name: "Remove The glowing seed" }));
    await user.type(screen.getByRole("textbox", { name: "Add something it must show" }), "A red door{Enter}");
    await user.type(screen.getByRole("textbox", { name: "Add something to avoid" }), "Crowds{Enter}");
    await user.click(screen.getByRole("button", { name: "Save brief" }));

    expect(onSave).toHaveBeenCalledTimes(1);
    const saved = onSave.mock.calls[0][0];
    expect(saved.must_show).toEqual([
      { id: "m1", text: "The lighthouse at night" },
      { id: "m2", text: "A red door" },
    ]);
    expect(saved.avoid).toEqual([
      { id: "a1", text: "Any text on screen" },
      { id: "a2", text: "Crowds" },
    ]);
    expect(saved.subject).toBe("A lighthouse keeper who finds a glowing seed");
  });

  it("edits an item in place and trims it", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async (_brief: Brief) => {});
    render(<BriefChecklist brief={makeBrief()} editable onSave={onSave} />);

    await user.click(screen.getByRole("button", { name: "Edit The glowing seed" }));
    const field = screen.getByRole("textbox", { name: "Must show item 1" });
    await user.clear(field);
    await user.type(field, "  A tiny seed  {Enter}");
    await user.click(screen.getByRole("button", { name: "Save brief" }));
    expect(onSave.mock.calls[0][0].must_show[0]).toEqual({ id: "m1", text: "A tiny seed" });
  });

  it("allows at most 5 must-show items and 80 characters each", async () => {
    const user = userEvent.setup();
    const five = makeBrief({
      must_show: ["m1", "m2", "m3", "m4", "m5"].map((id) => ({ id, text: `Item ${id}` })) as never,
    });
    render(<BriefChecklist brief={five} editable onSave={vi.fn()} />);
    expect(screen.queryByRole("textbox", { name: "Add something it must show" })).not.toBeInTheDocument();
    expect(screen.getByText("That is the most it can hold: 5.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove Item m5" }));
    expect(screen.getByRole("textbox", { name: "Add something it must show" })).toHaveAttribute(
      "maxlength",
      "80",
    );
  });

  it("shows the server's message inline and keeps the edits when saving is refused", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async () => {
      throw new ApiError(409, "The plan was approved, so the brief is locked.");
    });
    render(<BriefChecklist brief={makeBrief()} editable onSave={onSave} />);

    await user.click(screen.getByRole("button", { name: "Remove The glowing seed" }));
    await user.click(screen.getByRole("button", { name: "Save brief" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The plan was approved, so the brief is locked.",
    );
    // The edit is still there, and Save can be tried again.
    expect(screen.queryByText("The glowing seed")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save brief" })).toBeEnabled();
  });

  it("is read-only once the plan is approved", () => {
    render(<BriefChecklist brief={makeBrief()} editable={false} onSave={vi.fn()} />);
    expect(screen.getByText("The glowing seed")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save brief" })).not.toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("saves text typed in an Add field but not yet added", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn(async (_brief: Brief) => {});
    render(<BriefChecklist brief={makeBrief()} editable onSave={onSave} />);

    // Nothing changed yet, so there is nothing to save.
    expect(screen.queryByRole("button", { name: "Save brief" })).not.toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "Add something it must show" }), "A red door");
    await user.type(screen.getByRole("textbox", { name: "Add something to avoid" }), "Crowds");
    // Typing alone is a change: Save appears, no Add press needed.
    await user.click(screen.getByRole("button", { name: "Save brief" }));

    const saved = onSave.mock.calls[0][0];
    expect(saved.must_show.map((item) => item.text)).toEqual([
      "The glowing seed",
      "The lighthouse at night",
      "A red door",
    ]);
    expect(saved.avoid.map((item) => item.text)).toEqual(["Any text on screen", "Crowds"]);
    expect(saved.must_show[2].id).toBe("m3");
  });
});
