import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ShotFrame } from "./ShotFrame";

describe("ShotFrame", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("plays its clip muted and looping, and pauses on press", async () => {
    const pause = vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
    const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
    const user = userEvent.setup();
    render(<ShotFrame src="/a.mp4" label="Shot 1 draft" />);

    const video = screen.getByLabelText("Shot 1 draft", { selector: "video" }) as HTMLVideoElement;
    expect(video).toHaveAttribute("src", "/a.mp4");
    expect(video).toHaveAttribute("playsinline");
    expect(video.muted).toBe(true);
    expect(video.loop).toBe(true);
    expect(video.autoplay).toBe(true);

    await user.click(screen.getByRole("button", { name: "Pause Shot 1 draft" }));
    expect(pause).toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Play Shot 1 draft" }));
    expect(play).toHaveBeenCalled();
  });

  it("holds still for people who ask for less motion, until they press play", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce") }));
    render(<ShotFrame src="/a.mp4" label="Shot 1 draft" />);
    const video = screen.getByLabelText("Shot 1 draft", { selector: "video" }) as HTMLVideoElement;
    expect(video.autoplay).toBe(false);
    expect(screen.getByRole("button", { name: "Play Shot 1 draft" })).toBeInTheDocument();
  });

  it("without a clip it shows words and no player", () => {
    render(
      <ShotFrame src={null} label="Shot 1">
        Waiting
      </ShotFrame>,
    );
    expect(screen.getByText("Waiting")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
