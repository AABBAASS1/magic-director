// Plain-language error text shared by the screens: what happened, and what to do.
import { ApiError } from "../api/client";

export const OFFLINE =
  "Could not reach the server. Check that the backend is running, then try again.";

/** The server's own detail for an API error, or the offline message for anything else. */
export function errorText(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : OFFLINE;
}

/** "Input should be ..." becomes "Input should be ...." only when it lacks an end stop. */
export function sentence(text: string): string {
  return /[.!?]$/.test(text) ? text : `${text}.`;
}

export const WHOLE_NUMBER = "Enter the budget as a whole number of credits.";

/**
 * Plain words for the two budget mistakes people make most (a fraction, or 0 and below),
 * matched on the validator's wording. Any other refusal (for example a budget below the
 * credits already committed) is shown as the server said it, after `prefix`.
 */
export function budgetErrorText(caught: unknown, prefix = "Not saved:"): string {
  if (caught instanceof ApiError && caught.status === 422) {
    if (/valid integer/i.test(caught.message)) return WHOLE_NUMBER;
    if (/greater than or equal to 1/i.test(caught.message)) {
      return "The budget must be at least 1 credit.";
    }
  }
  return `${prefix} ${sentence(errorText(caught))}`;
}
