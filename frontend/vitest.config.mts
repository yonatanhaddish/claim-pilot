// Unit tests for the pure logic in src/lib (no browser or React needed).
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
    // describe/it/expect are globals (typed via src/vitest.d.ts) instead of being
    // imported from "vitest". Reason: on Windows, a terminal opened in "c:\..."
    // (lowercase drive, as VS Code does) makes that import load a second copy of
    // Vitest, and every test fails with "Cannot read properties of undefined".
    globals: true,
  },
});
