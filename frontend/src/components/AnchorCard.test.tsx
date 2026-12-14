import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { makeForecast, makeRun, makeShots } from "../test/fixtures";
import { AnchorCard } from "./AnchorCard";

function readyRun(overrides = {}) {
  return makeRun({
    status: "ANCHOR_READY",
    forecast: makeForecast({ anchor: 5 }),
    shots: makeShots(),
    anchor_url: "/api/media/run-1/anchor.png",
    anchor_can_regenerate: true,
    ...overrides,
  });
}

describe("AnchorCard", () => {
  it("shows the image and prices what happens next beside the one primary", async () => {
    const user = userEvent.setup();
    const onAccept = vi.fn(async () => {});
    render(<AnchorCard run={readyRun()} onAccept={onAccept} onRegenerate={vi.fn()} />);

    expect(screen.getByRole("img", { name: /first frame/i })).toHaveAttribute("src", "/api/media/run-1/anchor.png");
    // Next step = 1 draft (192) + 2 full-quality renders (288 each) from the forecast.
    const accept = screen.getByRole("button", { name: "Use this image, 768 credits" });
    expect(document.querySelectorAll(".button--primary")).toHaveLength(1);
    await user.click(accept);
    expect(onAccept).toHaveBeenCalledTimes(1);
  });

  it("offers one new image for 5 credits, and not after it was used", async () => {
    const user = userEvent.setup();
    const onRegenerate = vi.fn(async () => {});
    const { unmount } = render(<AnchorCard run={readyRun()} onAccept={vi.fn()} onRegenerate={onRegenerate} />);
    await user.click(screen.getByRole("button", { name: "Make a new one (5 credits)" }));
    expect(onRegenerate).toHaveBeenCalledTimes(1);
    unmount();

    render(<AnchorCard run={readyRun({ anchor_can_regenerate: false })} onAccept={vi.fn()} onRegenerate={vi.fn()} />);
    expect(screen.queryByRole("button", { name: /Make a new one/ })).not.toBeInTheDocument();
    expect(screen.getByText(/already used your one new image/)).toBeInTheDocument();
  });

  it("says it is making the first frame while there is no image yet", () => {
    render(
      <AnchorCard
        run={makeRun({ status: "DRAFTING", forecast: makeForecast({ anchor: 5 }), shots: makeShots() })}
        onAccept={vi.fn()}
        onRegenerate={vi.fn()}
      />,
    );
    expect(screen.getByText("Making the first frame…")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Use this image/ })).not.toBeInTheDocument();
  });

  it("shows the error and keeps the buttons when accepting fails", async () => {
    const user = userEvent.setup();
    const onAccept = vi.fn(async () => {
      throw new ApiError(409, "The run changed; reload.");
    });
    render(<AnchorCard run={readyRun()} onAccept={onAccept} onRegenerate={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: /Use this image/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The run changed; reload.");
    expect(screen.getByRole("button", { name: /Use this image/ })).toBeEnabled();
  });
});
