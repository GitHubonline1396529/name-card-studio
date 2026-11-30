import { describe, expect, it } from "vitest";

import { esc, fmtTime, shortId } from "../../web/shared.js";

describe("esc", () => {
  it("escapes HTML special characters", () => {
    expect(esc('<a href="x"> &')).toBe("&lt;a href=&quot;x&quot;&gt; &amp;");
  });

  it("renders nullish values as an empty string", () => {
    expect(esc(null)).toBe("");
    expect(esc(undefined)).toBe("");
  });

  it("keeps non-string values", () => {
    expect(esc(0)).toBe("0");
    expect(esc(false)).toBe("false");
  });
});

describe("shortId", () => {
  it("keeps the first eight characters", () => {
    expect(shortId("1234567890")).toBe("12345678");
  });

  it("handles missing identifiers", () => {
    expect(shortId("")).toBe("");
    expect(shortId(null)).toBe("");
  });
});

describe("fmtTime", () => {
  it("formats a local timestamp as MM-DD HH:mm", () => {
    const iso = new Date(2026, 0, 2, 3, 4, 5).toISOString();
    expect(fmtTime(iso)).toBe("01-02 03:04");
  });

  it("falls back to the trimmed raw text when parsing fails", () => {
    expect(fmtTime("not-a-date")).toBe("not-a-date");
  });

  it("returns an empty string for missing values", () => {
    expect(fmtTime("")).toBe("");
  });
});
