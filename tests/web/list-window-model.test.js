import { describe, expect, it } from "vitest";

import {
  LIST_PAGE_SIZE,
  nextWindowLimit,
  windowItems,
} from "../../web/list-window-model.js";

describe("windowItems", () => {
  it("returns the first page and the remaining count", () => {
    const items = Array.from({ length: 130 }, (_, index) => ({ index }));
    const result = windowItems(items, 60);

    expect(result.visible).toHaveLength(60);
    expect(result.visible[0]).toEqual({ index: 0 });
    expect(result.remaining).toBe(70);
  });

  it("returns the whole list when it fits in the window", () => {
    const items = [{ id: "a" }, { id: "b" }];

    expect(windowItems(items, 60)).toEqual({ visible: items, remaining: 0 });
  });

  it("clamps invalid and negative limits", () => {
    const items = [{ id: "a" }, { id: "b" }];

    expect(windowItems(items, -5)).toEqual({ visible: [], remaining: 2 });
    expect(windowItems(items, Number.NaN)).toEqual({
      visible: [],
      remaining: 2,
    });
    expect(windowItems(items, 1.9).visible).toEqual([{ id: "a" }]);
  });
});

describe("nextWindowLimit", () => {
  it("adds one configured page", () => {
    expect(nextWindowLimit(LIST_PAGE_SIZE)).toBe(LIST_PAGE_SIZE * 2);
  });
});
