import { describe, expect, it } from "vitest";

import {
  cardTitle,
  matchesFilter,
  mergeCardList,
  selectVisibleCards,
} from "../../web/archive-model.js";

const cards = [
  {
    id: "a",
    status: "collecting",
    created_at: "2026-01-01T10:00:00",
    entries: [{ name: "Alice", company: "Acme" }],
  },
  {
    id: "b",
    status: "ocr_running",
    created_at: "2026-01-03T10:00:00",
    entries: [{ name: "Bob", company: "Beta" }],
  },
  {
    id: "c",
    status: "done",
    created_at: "2026-01-02T10:00:00",
    entries: [{ name: "Carol", company: "Gamma" }],
  },
];

describe("matchesFilter", () => {
  it("accepts every card for the all filter", () => {
    expect(matchesFilter(cards[0], "all")).toBe(true);
    expect(matchesFilter(cards[2], "all")).toBe(true);
  });

  it("groups unrecognized statuses", () => {
    expect(matchesFilter(cards[0], "unrecognized")).toBe(true);
    expect(matchesFilter({ status: "ocr_done" }, "unrecognized")).toBe(true);
    expect(matchesFilter(cards[2], "unrecognized")).toBe(false);
  });

  it("matches running and failed groups", () => {
    expect(matchesFilter(cards[1], "running")).toBe(true);
    expect(matchesFilter({ status: "processing" }, "running")).toBe(true);
    expect(matchesFilter({ status: "ocr_failed" }, "failed")).toBe(true);
    expect(matchesFilter(cards[2], "failed")).toBe(false);
  });
});

describe("selectVisibleCards", () => {
  it("combines status and case-insensitive search", () => {
    expect(
      selectVisibleCards(cards, { filter: "done", query: "gamma" })
    ).toEqual([cards[2]]);
  });

  it("searches names, companies and identifiers", () => {
    expect(selectVisibleCards(cards, { query: "bob" })).toEqual([cards[1]]);
    expect(selectVisibleCards(cards, { query: "ACME" })).toEqual([cards[0]]);
    expect(selectVisibleCards(cards, { query: "carol" })).toEqual([cards[2]]);
  });

  it("returns every card when the query is empty", () => {
    expect(selectVisibleCards(cards)).toEqual(cards);
  });
});

describe("cardTitle", () => {
  it("prefers an explicit label", () => {
    expect(cardTitle({ label: "Primary", entries: [] })).toBe("Primary");
  });

  it("builds a title from the first named entry", () => {
    expect(cardTitle({ entries: [{ name: "Alice", company: "Acme" }] })).toBe(
      "Alice · Acme"
    );
  });

  it("falls back to the unrecognized label", () => {
    expect(cardTitle({ entries: [] })).toBe("未识别");
    expect(cardTitle(null)).toBe("");
  });
});

describe("mergeCardList", () => {
  it("merges an existing card without mutating the input", () => {
    const next = mergeCardList(cards, { id: "a", status: "done" });
    expect(next[0].status).toBe("done");
    expect(next[0].entries).toEqual(cards[0].entries);
    expect(cards[0].status).toBe("collecting");
  });

  it("prepends a new card", () => {
    const created = { id: "d", status: "collecting" };
    expect(mergeCardList(cards, created)[0]).toBe(created);
  });

  it("sorts created cards by time, newest first", () => {
    const created = {
      id: "d",
      status: "collecting",
      created_at: "2026-01-04T10:00:00",
    };
    const next = mergeCardList(cards, created, { created: true });
    expect(next.map((card) => card.id)).toEqual(["d", "b", "c", "a"]);
  });

  it("ignores cards without an identifier", () => {
    expect(mergeCardList(cards, {})).toBe(cards);
  });
});
