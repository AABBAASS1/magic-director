/** Matches the backend: PNG or JPEG, at most 10 MB (ANCHOR_MAX_UPLOAD_MB). */
export const ANCHOR_MAX_BYTES = 10 * 1024 * 1024;
const TYPES = ["image/png", "image/jpeg"];

/** The message to show for a file the backend would refuse, or null when it may go. */
export function checkAnchorFile(file: File): string | null {
  if (!TYPES.includes(file.type)) return "Use a PNG or JPEG photo. This file is neither.";
  if (file.size > ANCHOR_MAX_BYTES) return "That photo is over 10 MB. Pick a smaller one.";
  return null;
}
