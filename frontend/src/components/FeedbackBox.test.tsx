import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { makeProposal, makeShots } from "../test/fixtures";
import { FeedbackBox } from "./FeedbackBox";

const shot = () => makeShots()[1];

describe("FeedbackBox", () => {
  it("feedback shows old and new prompt and the price before spending", () => {
    const onConfirm = vi.fn();
    render(
      <FeedbackBox
        shot={{ ...shot(), proposal: makeProposal() }}
        enabled
        onPropose={vi.fn()}
        onConfirm={onConfirm}
        onCancel={vi.fn()}
      />,
    );

    const before = screen.getByText("Before").nextElementSibling;
    const after = screen.getByText("After").nextElementSibling;
    expect(before).toHaveTextContent("The main subject in action, detailed and realistic");
    expect(after).toHaveTextContent("The lighthouse fills the frame at night, the main subject in action");
    expect(screen.getByText("The lighthouse was missing, so the prompt now names it first.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apply change, 192 credits" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("sends the typed feedback, trimmed, and nothing when it is empty", async () => {
    const user = userEvent.setup();
    const onPropose = vi.fn(async () => {});
    render(<FeedbackBox shot={shot()} enabled onPropose={onPropose} onConfirm={vi.fn()} onCancel={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "Ask for a change" }));
    const send = screen.getByRole("button", { name: "Suggest a change" });
    expect(send).toBeDisabled();
    await user.type(screen.getByRole("textbox", { name: /What should change/ }), "  Make the bottle bigger ");
    expect(screen.getByText(/Free\. Nothing renders until you OK the price/)).toBeInTheDocument();
    await user.click(send);
    expect(onPropose).toHaveBeenCalledWith("Make the bottle bigger");
  });

  it("limits feedback to 500 characters", async () => {
    render(<FeedbackBox shot={shot()} enabled onPropose={vi.fn()} onConfirm={vi.fn()} onCancel={vi.fn()} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Ask for a change" }));
    expect(screen.getByRole("textbox", { name: /What should change/ })).toHaveAttribute("maxlength", "500");
  });

  it("keeps the old prompt on Cancel", async () => {
    const user = userEvent.setup();
    const onCancel = vi.fn(async () => {});
    const proposal = makeProposal();
    render(
      <FeedbackBox shot={{ ...shot(), proposal }} enabled onPropose={vi.fn()} onConfirm={vi.fn()} onCancel={onCancel} />,
    );
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledWith(proposal);
  });

  it("lists applied and cancelled changes compactly", () => {
    const history = [
      makeProposal({ id: "c1", status: "applied", feedback: "Make the bottle bigger" }),
      makeProposal({ id: "c2", status: "cancelled", feedback: "Add rain" }),
    ];
    render(<FeedbackBox shot={{ ...shot(), history }} enabled onPropose={vi.fn()} onConfirm={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.getByText("Changed: Make the bottle bigger")).toBeInTheDocument();
    expect(screen.getByText("Kept the old prompt: Add rain")).toBeInTheDocument();
  });

  it("shows only the changed words up front, and the full prompts behind See prompt", async () => {
    const user = userEvent.setup();
    const proposal = makeProposal({
      source: "check",
      old_prompt: "A hand holds a red cup near the window",
      new_prompt: "A hand holds a blue cup near the window, with the product in frame",
    });
    render(
      <FeedbackBox
        shot={{ ...shot(), proposal }}
        enabled
        primary
        onPropose={vi.fn()}
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
    expect(screen.getByText("Adds").parentElement).toHaveTextContent("Adds blue … with the product in frame");
    expect(screen.getByText("Drops").parentElement).toHaveTextContent("Drops red");
    // The whole prompt is one tap deeper.
    expect(screen.getByText("Before")).not.toBeVisible();
    await user.click(screen.getByText("See prompt"));
    expect(screen.getByText("Before")).toBeVisible();
    // A flagged shot's fix is the screen's primary.
    expect(screen.getByRole("button", { name: "Apply fix, 192 credits" })).toHaveClass("button--primary");
  });

  it("marks the added words in the new prompt and the removed words in the old one", () => {
    const proposal = makeProposal({
      old_prompt: "A hand holds a red cup near the window",
      new_prompt: "A hand holds a blue cup near the window with the product in frame",
    });
    render(
      <FeedbackBox shot={{ ...shot(), proposal }} enabled onPropose={vi.fn()} onConfirm={vi.fn()} onCancel={vi.fn()} />,
    );
    const before = screen.getByText("Before").nextElementSibling as HTMLElement;
    const after = screen.getByText("After").nextElementSibling as HTMLElement;
    expect([...before.querySelectorAll("del")].map((node) => node.textContent)).toEqual(["red"]);
    expect([...after.querySelectorAll("ins")].map((node) => node.textContent)).toEqual([
      "blue",
      "with",
      "the",
      "product",
      "in",
      "frame",
    ]);
    // The full text stays readable on both sides.
    expect(before).toHaveTextContent("A hand holds a red cup near the window");
    expect(after).toHaveTextContent("A hand holds a blue cup near the window with the product in frame");
  });

  it("names a check-made fix plainly in the history, not by its raw flag text", () => {
    const history = [
      makeProposal({ id: "c3", status: "applied", source: "check", feedback: "the product in use missing: Not shown" }),
    ];
    render(<FeedbackBox shot={{ ...shot(), history }} enabled onPropose={vi.fn()} onConfirm={vi.fn()} onCancel={vi.fn()} />);
    expect(screen.getByText("Changed: the suggested fix")).toBeInTheDocument();
    expect(screen.queryByText(/Not shown/)).not.toBeInTheDocument();
  });

  it("clears an old conflict message when a different proposal arrives", async () => {
    const user = userEvent.setup();
    const first = makeProposal({ id: "change-1", quote: 192 });
    const onConfirm = vi.fn().mockRejectedValue(new ApiError(409, "The shot changed meanwhile."));
    const { rerender } = render(
      <FeedbackBox shot={{ ...shot(), proposal: first }} enabled onPropose={vi.fn()} onConfirm={onConfirm} onCancel={vi.fn()} />,
    );
    await user.click(screen.getByRole("button", { name: "Apply change, 192 credits" }));
    expect(await screen.findByText(/The shot changed meanwhile/)).toBeInTheDocument();

    rerender(
      <FeedbackBox
        shot={{ ...shot(), proposal: makeProposal({ id: "change-2", quote: 192 }) }}
        enabled
        onPropose={vi.fn()}
        onConfirm={onConfirm}
        onCancel={vi.fn()}
      />,
    );
    expect(screen.queryByText(/The shot changed meanwhile/)).not.toBeInTheDocument();
  });
});
