import { describe, expect, it } from "vitest";

import {
  cooperatorAction,
  cooperatorLabel,
  filterCooperatorOptions,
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
