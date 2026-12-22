import { it, expect } from "vitest";
import { ApiError } from "@zeroone-delivery/api-client";
import { errorText, messages, localeOf, locales } from "../lib/i18n";
import { validate } from "../lib/validation";

it("keeps translation catalogs complete and defaults to English", () => {
  expect(localeOf()).toBe("en");
  expect(locales).toEqual(["en", "ru", "uk"]);
  for (const locale of locales) {
    expect(Object.keys(messages[locale]).sort()).toEqual(Object.keys(messages.en).sort());
    expect(Object.values(messages[locale]).every((s) => s.trim().length > 0)).toBe(true);
  }
});

it("uses localized fallback for unrecognized server codes", () => {
  for (const locale of locales) {
    const copy = messages[locale];
    expect(errorText(new ApiError("toString"), copy)).toBe(copy.server);
    expect(errorText(new ApiError("auth.invalid"), copy)).toBe(copy.invalid);
  }
});

it("validates normalized passwords only when creating new credentials", () => {
  expect(validate("login", "username", "abc", "", "")).toBeNull();
  expect(validate("login", "person@example.org", "abc", "", "")).toBeNull();
  expect(validate("register", "person@example.org", "abc", "", "")).toBe("reserved");
  expect(validate("register", "Admin", "abc", "", "")).toBe("reserved");
  expect(validate("register", "username", "e\u0301".repeat(14), "", "")).toBe("weak");
  expect(validate("register", "username", "e\u0301".repeat(15), "é".repeat(15), "")).toBeNull();
  expect(validate("recover", "username", "A".repeat(15), "B".repeat(15), "code")).toBe("mismatch");
});

it("uses the account date across midnight and falls back safely for unknown zones", async () => {
  const { accountDate }=await import("@/lib/dates");
  const stamp = new Date("2026-01-01T23:00:00Z");
  expect(accountDate("en","Europe/Kyiv").format(stamp)).toContain("Jan 2");
  expect(accountDate("en","missing/timezone").format(stamp)).toContain("Jan 1");
});
