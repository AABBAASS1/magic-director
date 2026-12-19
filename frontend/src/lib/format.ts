// Credit figures are integers shown with thousands separators. Negatives use the real
// minus sign U+2212 ("−192"), which lines up with the digits and matches the backend's
// formulas, instead of the shorter ASCII hyphen.
const grouped = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

export const MINUS = "−";

export function formatCredits(credits: number): string {
  const digits = grouped.format(Math.abs(credits));
  return credits < 0 ? `${MINUS}${digits}` : digits;
}

/** A rate such as 0.5 shown the way the backend's formulas show it: "0.50". */
export function formatRate(rate: number): string {
  return rate.toFixed(2);
}
