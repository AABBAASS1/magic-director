import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MONTHLY_CREDITS_KEY, useMonthlyCredits } from "./useMonthlyCredits";

describe("useMonthlyCredits", () => {
  afterEach(() => {
    localStorage.clear();
  });

  it("stores monthly credits in localStorage and reads them back", () => {
    const first = renderHook(() => useMonthlyCredits());
    expect(first.result.current[0]).toBeUndefined();

    act(() => first.result.current[1](10000));
    expect(localStorage.getItem(MONTHLY_CREDITS_KEY)).toBe("10000");
    expect(first.result.current[0]).toBe(10000);

    const second = renderHook(() => useMonthlyCredits());
    expect(second.result.current[0]).toBe(10000);
  });

  it("clearing the field forgets the value, and junk in storage is ignored", () => {
    localStorage.setItem(MONTHLY_CREDITS_KEY, "lots");
    const { result } = renderHook(() => useMonthlyCredits());
    expect(result.current[0]).toBeUndefined();

    act(() => result.current[1](5000));
    act(() => result.current[1](undefined));
    expect(localStorage.getItem(MONTHLY_CREDITS_KEY)).toBeNull();
  });
});
