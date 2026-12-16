import { describe, expect, it } from "vitest";

import {
  cooperatorAction,
  cooperatorLabel,
  countFilterValues,
  createEmptyFilters,
  filterCooperatorOptions,
  matchesDataFilters,
  toggleFilterValue,
} from "../../web/data-view-model.js";

const users = [
  { username: "alice", label: "Alice", role: "user", role_label: "普通用户" },
  { username: "bob", label: "鲍勃", role: "admin", role_label: "管理员" },
];

describe("filterCooperatorOptions", () => {
  it("matches display names and login names", () => {
    expect(filterCooperatorOptions(users, "ali")).toEqual([users[0]]);
    expect(filterCooperatorOptions(users, "鲍")).toEqual([users[1]]);
    expect(filterCooperatorOptions(users, "BOB")).toEqual([users[1]]);
  });

  it("returns every option for an empty query", () => {
    expect(filterCooperatorOptions(users, "   ")).toEqual(users);
    expect(filterCooperatorOptions(undefined, "")).toEqual([]);
  });
});

describe("cooperatorLabel", () => {
  it("prefers the server label and falls back to the login name", () => {
    expect(
      cooperatorLabel({ cooperator: "alice", cooperator_label: "Alice" })
    ).toBe("Alice");
    expect(cooperatorLabel({ cooperator: "alice" })).toBe("alice");
    expect(cooperatorLabel({})).toBe("未指派");
  });
});

describe("cooperatorAction", () => {
  it("lets an uploader assign an empty card to anyone", () => {
    expect(
      cooperatorAction({ created_by: "alice", cooperator: "" }, "alice", "user")
    ).toEqual({
      canOpen: true,
      canClear: false,
      label: "指派",
    });
  });

  it("lets an uploader reassign or clear the card", () => {
    expect(
      cooperatorAction(
        { created_by: "alice", cooperator: "alice" },
        "alice",
        "user"
      )
    ).toEqual({
      canOpen: true,
      canClear: true,
      label: "修改",
    });
    expect(
      cooperatorAction(
        { created_by: "alice", cooperator: "bob" },
        "alice",
        "user"
      )
    ).toEqual({
      canOpen: true,
      canClear: true,
      label: "修改",
    });
  });

  it("hides the action for a non-uploader normal user", () => {
    const card = { created_by: "bob", cooperator: "" };
    expect(cooperatorAction(card, "alice", "user")).toEqual({
      canOpen: false,
      canClear: false,
      label: "",
    });
    expect(
      cooperatorAction(
        { created_by: "bob", cooperator: "alice" },
        "alice",
        "user"
      )
    ).toEqual({
      canOpen: false,
      canClear: false,
      label: "",
    });
  });

  it("lets managers reassign or clear any card", () => {
    expect(
      cooperatorAction(
        { created_by: "bob", cooperator: "bob" },
        "alice",
        "admin"
      )
    ).toEqual({
      canOpen: true,
      canClear: true,
      label: "修改",
    });
    expect(
      cooperatorAction({ created_by: "bob", cooperator: "" }, "alice", "su")
    ).toEqual({
      canOpen: true,
      canClear: false,
      label: "指派",
    });
  });
});

function card(overrides = {}) {
  return {
    nature: "已是客户",
    my_wechat_contact: "已加",
    wechat_mark_summary: {},
    needs_review: false,
    is_duplicate: false,
    status: "done",
    entries: [{ has_qr: true }],
    ...overrides,
  };
}

describe("toggleFilterValue", () => {
  it("adds, removes and moves values between modes", () => {
    const filters = createEmptyFilters(["nature"]);
    toggleFilterValue(filters, "nature", "已是客户", "include");
    expect([...filters.nature.include]).toEqual(["已是客户"]);
    expect(filters.nature.exclude.size).toBe(0);

    toggleFilterValue(filters, "nature", "已是客户", "exclude");
    expect(filters.nature.include.size).toBe(0);
    expect([...filters.nature.exclude]).toEqual(["已是客户"]);

    toggleFilterValue(filters, "nature", "已是客户", "exclude");
    expect(filters.nature.exclude.size).toBe(0);
  });

  it("ignores unknown groups", () => {
    const filters = createEmptyFilters(["nature"]);
    toggleFilterValue(filters, "missing", "已是客户", "include");
    expect(countFilterValues(filters)).toBe(0);
  });
});

describe("matchesDataFilters", () => {
  it("ORs include values and negates exclude values within a group", () => {
    const filters = createEmptyFilters(["nature"]);
    toggleFilterValue(filters, "nature", "已是客户", "include");
    toggleFilterValue(filters, "nature", "潜在客户", "include");
    expect(matchesDataFilters(card(), filters)).toBe(true);
    expect(matchesDataFilters(card({ nature: "潜在客户" }), filters)).toBe(
      true
    );
    expect(matchesDataFilters(card({ nature: "已是供应商" }), filters)).toBe(
      false
    );

    const excluded = createEmptyFilters(["nature"]);
    toggleFilterValue(excluded, "nature", "已是供应商", "exclude");
    expect(matchesDataFilters(card(), excluded)).toBe(true);
    expect(matchesDataFilters(card({ nature: "已是供应商" }), excluded)).toBe(
      false
    );
  });

  it("ANDs different groups with search applied separately", () => {
    const filters = createEmptyFilters(["nature", "has_qr"]);
    toggleFilterValue(filters, "nature", "已是客户", "include");
    toggleFilterValue(filters, "has_qr", "yes", "include");
    expect(matchesDataFilters(card(), filters)).toBe(true);
    expect(
      matchesDataFilters(card({ entries: [{ has_qr: false }] }), filters)
    ).toBe(false);
  });

  it("matches booleans and status groups", () => {
    const filters = createEmptyFilters(["needs_review", "has_qr", "status"]);
    toggleFilterValue(filters, "needs_review", "yes", "include");
    toggleFilterValue(filters, "has_qr", "no", "exclude");
    toggleFilterValue(filters, "status", "failed", "include");
    expect(matchesDataFilters(card({ status: "ocr_failed" }), filters)).toBe(
      false
    );
    expect(
      matchesDataFilters(
        card({ status: "ocr_failed", needs_review: true }),
        filters
      )
    ).toBe(true);
  });

  it("matches and excludes the duplicate flag", () => {
    const duplicates = createEmptyFilters(["is_duplicate"]);
    toggleFilterValue(duplicates, "is_duplicate", "yes", "include");
    expect(matchesDataFilters(card({ is_duplicate: true }), duplicates)).toBe(
      true
    );
    expect(matchesDataFilters(card({ is_duplicate: false }), duplicates)).toBe(
      false
    );

    const unique = createEmptyFilters(["is_duplicate"]);
    toggleFilterValue(unique, "is_duplicate", "no", "include");
    expect(matchesDataFilters(card({ is_duplicate: true }), unique)).toBe(
      false
    );
    expect(matchesDataFilters(card({ is_duplicate: false }), unique)).toBe(
      true
    );

    const notDuplicate = createEmptyFilters(["is_duplicate"]);
    toggleFilterValue(notDuplicate, "is_duplicate", "yes", "exclude");
    expect(matchesDataFilters(card({ is_duplicate: true }), notDuplicate)).toBe(
      false
    );
    expect(
      matchesDataFilters(card({ is_duplicate: false }), notDuplicate)
    ).toBe(true);
  });

  it("uses the selected WeChat scope", () => {
    const filters = createEmptyFilters(["wechat_contact"]);
    toggleFilterValue(filters, "wechat_contact", "已加", "include");
    const cardWithTeamMark = card({
      my_wechat_contact: "未加",
      wechat_mark_summary: { 已加: ["bob"] },
    });
    expect(matchesDataFilters(cardWithTeamMark, filters)).toBe(false);
    expect(
      matchesDataFilters(cardWithTeamMark, filters, { scope: "team" })
    ).toBe(true);
  });
});

describe("countFilterValues", () => {
  it("counts include and exclude selections", () => {
    const filters = createEmptyFilters(["nature", "has_qr"]);
    toggleFilterValue(filters, "nature", "已是客户", "include");
    toggleFilterValue(filters, "nature", "已是供应商", "exclude");
    toggleFilterValue(filters, "has_qr", "yes", "include");
    expect(countFilterValues(filters)).toBe(3);
  });
});
