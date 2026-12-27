// Too much text was the first thing a viewer said against the old UI, so each step has a
// limit on the words it shows. Over it, cut something before you raise the number.
import { screen } from "@testing-library/react";
import { type ComponentType, createElement } from "react";
import { describe, expect, it } from "vitest";
import type { RunOut } from "../api/types";
import { DraftsScreen } from "../screens/DraftsScreen";
import { FinalScreen } from "../screens/FinalScreen";
import { PlanScreen } from "../screens/PlanScreen";
import { makeBrief, makeCheck, makeForecast, makeProposal, makeRun, makeShots, makeTally } from "./fixtures";
import { renderStep } from "./renderStep";

/** Words on screen: not what is spoken only, nor what sits inside a closed fold. */
function visibleWords(): string[] {
  const words: string[] = [];
  const read = (node: Node) => {
    if (node instanceof Text) words.push(...(node.data.match(/\S+/g) ?? []));
    if (!(node instanceof Element)) return;
    if (node.classList.contains("visually-hidden")) return;
    const closed = node instanceof HTMLDetailsElement && !node.open;
    for (const child of node.childNodes) {
      if (!closed || (child instanceof Element && child.tagName === "SUMMARY")) read(child);
    }
  };
  read(document.body);
  return words;
}

const brief = makeBrief();
const drafted = makeShots().map((shot) => ({
  ...shot,
  status: "DRAFT_READY" as const,
  draft_url: `/api/media/run-1/${shot.id}.mp4`,
  covers: ["m1", "m2"],
}));
const flagged = drafted.map((shot, index) =>
  index === 1 ? { ...shot, check: makeCheck(), proposal: makeProposal({ source: "check" }) } : shot,
);
const base = { brief, forecast: makeForecast() };

const SCREENS: [name: string, step: "plan" | "drafts" | "final", Screen: ComponentType, run: RunOut, limit: number][] = [
  ["Plan", "plan", PlanScreen, makeRun({ ...base, shots: makeShots() }), 70],
  [
    "Shot pictures",
    "drafts",
    DraftsScreen,
    makeRun({
      ...base,
      status: "PREVIEWS_READY",
      shots: makeShots().map((shot) => ({ ...shot, still_url: `/api/media/run-1/${shot.id}.png` })),
    }),
    45,
  ],
  ["Drafts with a fix", "drafts", DraftsScreen, makeRun({ ...base, status: "DRAFTS_READY", shots: flagged }), 80],
  [
    "Final",
    "final",
    FinalScreen,
    makeRun({
      ...base,
      status: "FINAL_READY",
      shots: drafted.map((shot) => ({ ...shot, status: "FINAL_READY" as const })),
      video_url: "/api/runs/run-1/video",
      tally: makeTally({ spent: 1680, saved: 336, closed: true }),
    }),
    45,
  ],
];

describe("word budget", () => {
  it.each(SCREENS)("%s keeps to its limit", (_name, step, Screen, run, limit) => {
    renderStep(step, createElement(Screen), run);
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    const words = visibleWords();
    expect(words.length, words.join(" ")).toBeLessThanOrEqual(limit);
  });
});
