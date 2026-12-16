import { afterEach, describe, expect, it, vi } from "vitest";

import {
  copyText,
  esc,
  fmtTime,
  recentErrors,
  shortId,
} from "../../web/shared.js";

const originalExecCommand = document.execCommand;

function stubClipboard(writeText) {
  Object.defineProperty(navigator, "clipboard", {
    value: writeText ? { writeText } : undefined,
    configurable: true,
  });
}

afterEach(() => {
  Object.defineProperty(navigator, "clipboard", {
    value: undefined,
    configurable: true,
  });
  document.execCommand = originalExecCommand;
});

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

describe("recentErrors", () => {
  it("collapses repeated messages while keeping recent order", () => {
    expect(recentErrors(["A", "B", "A", "A"], 3)).toEqual(["B", "A"]);
  });

  it("keeps distinct messages and limits the result", () => {
    expect(recentErrors(["A", "B", "C", "D"], 3)).toEqual(["B", "C", "D"]);
    expect(recentErrors(["A", "B", "C", "A"], 2)).toEqual(["C", "A"]);
  });

  it("handles missing errors and invalid limits", () => {
    expect(recentErrors(null, 3)).toEqual([]);
    expect(recentErrors(["A"], 0)).toEqual([]);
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

describe("copyText", () => {
  it("uses the async clipboard API when available", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    stubClipboard(writeText);

    await expect(copyText("card-1")).resolves.toBe(true);
    expect(writeText).toHaveBeenCalledWith("card-1");
  });

  it("falls back to execCommand without the clipboard API", async () => {
    stubClipboard(undefined);
    document.execCommand = vi.fn(() => {
      expect(document.querySelector("textarea").value).toBe("card-1");
      return true;
    });

    await expect(copyText("card-1")).resolves.toBe(true);
    expect(document.execCommand).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).toBeNull();
  });

  it("falls back when the clipboard API rejects", async () => {
    stubClipboard(vi.fn().mockRejectedValue(new Error("blocked")));
    document.execCommand = vi.fn(() => true);

    await expect(copyText("card-1")).resolves.toBe(true);
    expect(document.execCommand).toHaveBeenCalledWith("copy");
  });

  it("reports failure when execCommand returns false", async () => {
    stubClipboard(undefined);
    document.execCommand = vi.fn(() => false);

    await expect(copyText("card-1")).resolves.toBe(false);
  });

  it("reports failure when execCommand throws", async () => {
    stubClipboard(undefined);
    document.execCommand = vi.fn(() => {
      throw new Error("denied");
    });

    await expect(copyText("card-1")).resolves.toBe(false);
  });

  it("reports failure when no copy mechanism exists", async () => {
    stubClipboard(undefined);
    document.execCommand = undefined;

    await expect(copyText("card-1")).resolves.toBe(false);
  });

  it("skips empty text", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    stubClipboard(writeText);

    await expect(copyText("")).resolves.toBe(false);
    expect(writeText).not.toHaveBeenCalled();
  });
});
