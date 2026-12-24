import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ShotOut } from "../api/types";
import { makeCheck, makeShots } from "../test/fixtures";
import { ShotStrip } from "./ShotStrip";

function shots(): ShotOut[] {
  const [a, b, c] = makeShots();
  return [
    { ...a, status: "DRAFT_READY", draft_url: "/a.mp4", check: makeCheck({ flagged: false }) },
    { ...b, status: "DRAFT_READY", draft_url: "/b.mp4", check: makeCheck() },
    { ...c, status: "DRAFTING" },
  ];
}

describe("ShotStrip", () => {
  it("lists every shot in story order, with its state in words", () => {
    // Given out of order: the strip still reads 1, 2, 3.
    const [a, b, c] = shots();
    render(<ShotStrip shots={[b, c, a]} />);

    const items = within(screen.getByRole("list", { name: "Shots at a glance" })).getAllByRole(
      "listitem",
    );
    expect(items.map((item) => item.textContent)).toEqual([
      "Shot 1On brief",
      "Shot 2Needs a fix",
      "Shot 3Rendering",
    ]);
  });

  it("links each tile to its shot card", () => {
    render(<ShotStrip shots={shots()} />);
    expect(screen.getByRole("link", { name: /Shot 2/ })).toHaveAttribute("href", "#shot-1");
  });

  it("plays a rendered clip as the thumbnail, muted and looping", () => {
    render(<ShotStrip shots={shots()} />);
    const video = screen.getByLabelText("Shot 1 clip") as HTMLVideoElement;
    expect(video).toHaveAttribute("src", "/a.mp4");
    expect(video.muted).toBe(true);
    expect(video.loop).toBe(true);
  });

  it("says Approved once a shot is approved", () => {
    const [a, b, c] = shots();
    render(<ShotStrip shots={[{ ...a, status: "APPROVED" }, b, c]} />);
    expect(screen.getByText("Approved")).toBeInTheDocument();
  });
});
