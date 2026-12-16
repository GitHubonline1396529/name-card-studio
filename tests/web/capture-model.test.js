import { describe, expect, it } from "vitest";

import {
  CAPTURE_PRESETS,
  CAPTURE_QUALITY_ORDER,
  normalizeCaptureQuality,
  resolveCapturePreset,
} from "../../web/capture-model.js";

describe("normalizeCaptureQuality", () => {
  it("keeps known preset ids", () => {
    CAPTURE_QUALITY_ORDER.forEach((id) => {
      expect(normalizeCaptureQuality(id)).toBe(id);
    });
  });

  it("falls back to standard for missing or unknown values", () => {
    expect(normalizeCaptureQuality("")).toBe("standard");
    expect(normalizeCaptureQuality(null)).toBe("standard");
    expect(normalizeCaptureQuality("turbo")).toBe("standard");
  });
});

describe("resolveCapturePreset", () => {
  it("returns the matching compression settings", () => {
    expect(resolveCapturePreset("hd")).toEqual(CAPTURE_PRESETS.hd);
    expect(resolveCapturePreset("lite")).toEqual(CAPTURE_PRESETS.lite);
  });

  it("uses the standard preset for unknown ids", () => {
    expect(resolveCapturePreset("turbo")).toEqual(CAPTURE_PRESETS.standard);
  });
});
