export interface DiffPart {
  text: string;
  /** "same" in both prompts, "removed" only in the old one, "added" only in the new one. */
  kind: "same" | "removed" | "added";
}

// Punctuation is its own token, so "hour" and "hour," share the word and only the comma differs.
const PUNCTUATION = /^[,.;:!?…]+$/;
const words = (text: string) => text.match(/[^\s,.;:!?…]+|[,.;:!?…]+/g) ?? [];

/** Puts parts back into text: a space before each word, none before punctuation. */
export const joinParts = (parts: DiffPart[]) =>
  parts.map((part, index) => (index > 0 && !PUNCTUATION.test(part.text) ? " " : "") + part.text).join("");

/**
 * A word-level diff by longest common subsequence. Returns the old prompt's parts
 * (same + removed) and the new prompt's parts (same + added), so each side still reads
 * as its full text with the changes marked.
 */
export function wordDiff(before: string, after: string): { before: DiffPart[]; after: DiffPart[] } {
  const a = words(before);
  const b = words(after);
  // lengths[i][j] = longest common run of a[i..] and b[j..].
  const lengths = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lengths[i][j] = a[i] === b[j] ? lengths[i + 1][j + 1] + 1 : Math.max(lengths[i + 1][j], lengths[i][j + 1]);
    }
  }
  const left: DiffPart[] = [];
  const right: DiffPart[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      left.push({ text: a[i], kind: "same" });
      right.push({ text: b[j], kind: "same" });
      i++;
      j++;
    } else if (j < b.length && (i === a.length || lengths[i][j + 1] >= lengths[i + 1][j])) {
      right.push({ text: b[j++], kind: "added" });
    } else {
      left.push({ text: a[i++], kind: "removed" });
    }
  }
  return { before: left, after: right };
}
