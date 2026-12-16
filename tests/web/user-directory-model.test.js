import { describe, expect, it } from "vitest";

import {
  buildUserLabels,
  labelFor,
  userSearchText,
} from "../../web/user-directory-model.js";

describe("buildUserLabels", () => {
  it("maps login names to display labels", () => {
    expect(
      buildUserLabels([
        { username: "alice", label: "Alice Chen" },
        { username: "bob", label: "鲍勃" },
      ])
    ).toEqual({ alice: "Alice Chen", bob: "鲍勃" });
  });

  it("skips invalid entries and falls back to the login name", () => {
    expect(
      buildUserLabels([null, { username: "carol", label: "" }, {}])
    ).toEqual({ carol: "carol" });
    expect(buildUserLabels(undefined)).toEqual({});
  });
});

describe("labelFor", () => {
  it("returns the display label or the login name fallback", () => {
    const labels = { alice: "Alice Chen" };
    expect(labelFor(labels, "alice")).toBe("Alice Chen");
    expect(labelFor(labels, "deleted-user")).toBe("deleted-user");
    expect(labelFor(undefined, "bob")).toBe("bob");
    expect(labelFor(labels, "")).toBe("");
  });
});

describe("userSearchText", () => {
  it("includes both the display label and the login name", () => {
    const labels = { alice: "Alice Chen" };
    expect(userSearchText(labels, "alice")).toBe("Alice Chen alice");
    expect(userSearchText(labels, "bob")).toBe("bob");
    expect(userSearchText(labels, "")).toBe("");
  });
});
