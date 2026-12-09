/**
 * Vitest configuration for frontend unit tests.
 *
 * Collects tests under `tests/web` in jsdom, restores mocks and clears
 * them between tests. Run `npm run test` or `npm run check`.
 *
 * See docs/development/testing.md and
 * docs/development/repository-files.md.
 */
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["tests/web/**/*.test.js"],
    restoreMocks: true,
    clearMocks: true,
  },
});
