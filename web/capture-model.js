/* Pure capture presets shared by the capture dialog and card detail view. */

export const CAPTURE_QUALITY_KEY = "name-card-studio.capture-quality";

export const CAPTURE_QUALITY_ORDER = ["hd", "standard", "lite", "original"];

export const CAPTURE_PRESETS = {
  hd: { maxSide: 3000, quality: 0.9, label: "高清" },
  standard: { maxSide: 2400, quality: 0.85, label: "标准" },
  lite: { maxSide: 1600, quality: 0.75, label: "省流" },
  original: { maxSide: 0, quality: 0.9, label: "原图" },
};

/**
 * Normalize a stored or selected capture preset id.
 *
 * @param {string | null | undefined} value - Preset id from storage or a
 * select element.
 * @returns {string} Known preset id, or `standard` for invalid input.
 */
export function normalizeCaptureQuality(value) {
  if (value && Object.hasOwn(CAPTURE_PRESETS, value)) {
    return value;
  }
  return "standard";
}

/**
 * Resolve a capture preset id to its compression settings.
 *
 * @param {string | null | undefined} value - Preset id from storage or a
 * select element.
 * @returns {{maxSide: number, quality: number, label: string}} Compression
 * settings for the preset.
 */
export function resolveCapturePreset(value) {
  return CAPTURE_PRESETS[normalizeCaptureQuality(value)];
}
