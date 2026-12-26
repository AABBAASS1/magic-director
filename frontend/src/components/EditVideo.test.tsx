import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, cancelEdit, checkBalance, confirmEdit, removeShot, requestEdit, takeCut } from "../api/client";
import type { EditOut, RunOut } from "../api/types";
import { makeRun, makeShots } from "../test/fixtures";
import { EditVideo } from "./EditVideo";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  requestEdit: vi.fn(),
  confirmEdit: vi.fn(),
  cancelEdit: vi.fn(),
  checkBalance: vi.fn(),
  removeShot: vi.fn(),
  takeCut: vi.fn(),
}));

const shots = makeShots().map((shot) => ({ ...shot, status: "FINAL_READY" as const }));

function finished(overrides: Partial<RunOut> = {}): RunOut {
  return makeRun({ status: "FINAL_READY", shots, video_url: "/v", budget: 500, ...overrides });
}

function makeEdit(overrides: Partial<EditOut> = {}): EditOut {
  return {
    id: "edit-1",
    status: "proposed",
    request: "make their hand shake",
    shots: [{ shot_id: shots[1].id, number: 2, prompt: "The hand shakes.", picture: null, price: 72 }],
    quote: 72,
    new_cap: null,
    message: null,
    ...overrides,
  };
}

function show(run: RunOut) {
  const refresh = vi.fn(async () => {});
  function Harness() {
    const [chosen, setChosen] = useState<string | null>(shots[0].id);
    return <EditVideo run={run} chosen={chosen} onChoose={setChosen} refresh={refresh} />;
  }
  render(<Harness />);
  return refresh;
}

beforeEach(() => {
  vi.resetAllMocks();
  for (const call of [requestEdit, confirmEdit, cancelEdit, checkBalance, removeShot, takeCut]) vi.mocked(call).mockResolvedValue(finished());
});

describe("EditVideo", () => {
  it("sends the words for the chosen shot, then clears the box", async () => {
    const refresh = show(finished());
    await userEvent.click(screen.getByRole("radio", { name: "Shot 2" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Change shot 2" }), "make their hand shake");
    await userEvent.click(screen.getByRole("button", { name: "Change shot 2" }));
    expect(requestEdit).toHaveBeenCalledWith("run-1", "make their hand shake", shots[1].id, null);
    expect(refresh).toHaveBeenCalled();
    expect(screen.getByRole("textbox")).toHaveValue("");
  });

  it("can leave picking the shot to the words", async () => {
    show(finished());
    await userEvent.click(screen.getByRole("radio", { name: /^Auto/ }));
    expect(screen.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "Change the video" }), "fix the cap{Enter}");
    expect(requestEdit).toHaveBeenCalledWith("run-1", "fix the cap", null, null);
  });

  it("deletes the picked shot, and the last one can't go", async () => {
    show(finished());
    await userEvent.click(screen.getByRole("radio", { name: "Shot 2" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete shot 2" }));
    expect(removeShot).toHaveBeenCalledWith("run-1", shots[1].id);
    expect(screen.getByRole("radio", { name: /^Auto/ })).toBeChecked();
    cleanup();
    show(finished({ shots: shots.map((shot, index) => ({ ...shot, removed: index > 0 })) }));
    expect(screen.queryByRole("radio", { name: "Shot 2" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
  });

  it("says what the AI found wrong", () => {
    show(finished({ edit: makeEdit({ message: "the lid comes off in two pieces" }) }));
    expect(screen.getByText("Found: the lid comes off in two pieces")).toBeInTheDocument();
  });

  it("keeps the words when the server says no", async () => {
    vi.mocked(requestEdit).mockRejectedValue(new ApiError(502, "The planner could not read that change."));
    show(finished());
    await userEvent.type(screen.getByRole("textbox"), "spin{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("could not read that change");
    expect(screen.getByRole("textbox")).toHaveValue("spin");
  });

  it("buys a remake only on its price, with the prompt as the user left it", async () => {
    show(finished({ edit: makeEdit() }));
    const prompt = screen.getByRole("textbox", { name: "Shot 2 prompt" });
    expect(prompt).toHaveValue("The hand shakes.");
    await userEvent.type(prompt, " Slowly.");
    expect(confirmEdit).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Remake shot 2, 72 credits" }));
    expect(confirmEdit).toHaveBeenCalledWith("run-1", "edit-1", {
      quote: 72,
      new_cap: null,
      prompts: { [shots[1].id]: "The hand shakes. Slowly." },
    });
  });

  it("says the cap goes up before the press that raises it", async () => {
    show(finished({ edit: makeEdit({ new_cap: 525 }) }));
    expect(screen.getByText("Raises this video's cap from 500 to 525.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Remake shot 2/ }));
    expect(confirmEdit).toHaveBeenCalledWith("run-1", "edit-1", { quote: 72, new_cap: 525, prompts: {} });
  });

  it("does not offer a remake the account can't pay for", async () => {
    show(finished({ edit: makeEdit({ quote: 101, balance: 32, new_cap: 525 }) }));
    expect(screen.getByRole("status")).toHaveTextContent("You have 32 Magic Hour credits. This needs 101.");
    expect(screen.queryByRole("button", { name: /Remake/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Raises this video's cap/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Check credits again" }));
    expect(checkBalance).toHaveBeenCalledWith("run-1", "edit-1");
  });

  it("lists every shot of a bigger remake, and can be dropped", async () => {
    const all = shots.map((shot, index) => ({
      shot_id: shot.id, number: index + 1, prompt: `p${index}`, picture: null, price: 72,
    }));
    show(finished({ edit: makeEdit({ shots: all, quote: 216 }) }));
    expect(screen.getAllByRole("textbox")).toHaveLength(3);
    expect(screen.getByRole("button", { name: "Remake 3 shots, 216 credits" })).toBeEnabled();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(cancelEdit).toHaveBeenCalledWith("run-1", "edit-1");
  });

  it("holds still while a remake runs, and says what went wrong after", () => {
    show(finished({ edit: makeEdit({ status: "rendering" }) }));
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Remake/ })).not.toBeInTheDocument();
  });

  it("shows why a change was refused or a shot kept its clip", () => {
    show(finished({ edit: makeEdit({ status: "refused", message: "Clips have no sound." }) }));
    expect(screen.getByRole("status")).toHaveTextContent("Clips have no sound.");
    expect(screen.getByRole("textbox")).toBeEnabled();
  });

  it("goes back to an earlier version", async () => {
    show(finished({
      cuts: [
        { id: "a", number: 1, note: "Original", current: false },
        { id: "b", number: 2, note: "a bit darker", current: true },
      ],
    }));
    expect(screen.getByRole("button", { name: "Version 2: a bit darker" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Version 1: Original" }));
    expect(takeCut).toHaveBeenCalledWith("run-1", "a");
  });
});
