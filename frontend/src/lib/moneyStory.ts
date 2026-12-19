import type { ShotOut, Tally } from "../api/types";
import { formatCredits } from "./format";

/** Re-rolls that happened on drafted shots: every draft after the first one. A count, not money. */
function draftRerolls(shots: ShotOut[]): number {
  return shots
    .filter((shot) => shot.policy === "draft")
    .reduce((sum, shot) => sum + Math.max(0, shot.draft_attempts - 1), 0);
}

/**
 * The run's money in one plain sentence (critique F6), so a negative saving reads as
 * what it is (drafting cost more than it caught) rather than as an error.
 */
export function moneySentence(tally: Tally, shots: ShotOut[]): string | null {
  if (tally.baseline_actual === null) return null;
  const opening = `Without drafts, every render would have been full quality: ${formatCredits(tally.baseline_actual)} credits.`;
  const cost = formatCredits(tally.spent);
  const rerolls = draftRerolls(shots);
  const difference = formatCredits(Math.abs(tally.saved));

  if (tally.saved > 0) {
    const caught = rerolls === 1 ? "1\u00a0re-roll was" : `${rerolls}\u00a0re-rolls were`;
    return `${opening} ${caught} caught at draft price, so this run cost ${cost}, ${difference} less.`;
  }
  if (tally.saved === 0) {
    return `${opening} Drafting broke even: this run cost the same, ${cost}.`;
  }
  if (rerolls === 0) {
    return `${opening} No draft needed a re-roll, so drafting caught nothing: this run cost ${cost}, ${difference} more.`;
  }
  const happened = rerolls === 1 ? "1\u00a0re-roll" : `${rerolls}\u00a0re-rolls`;
  return `${opening} ${happened} at draft price did not cover what the drafts cost: this run cost ${cost}, ${difference} more.`;
}
