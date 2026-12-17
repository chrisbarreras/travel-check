// Browser tests (research R6). All projects except `smoke` run against the production build
// served locally, with every request outside that server blocked (FR-022). Screenshots are
// compared only inside the pinned Playwright container, so they match on every machine.
import { defineConfig, devices } from "@playwright/test";

const inDocker = process.env.PLAYWRIGHT_DOCKER === "1";
const smokeUrl = process.env.SMOKE_URL;
// The base path the build was made for: "/" locally, "/travel-check/" for GitHub Pages.
const base = process.env.PREVIEW_BASE ?? "/";
const local = `http://127.0.0.1:4173${base}`;

if (!inDocker && !smokeUrl && process.env.TEST_WORKER_INDEX === undefined) {
  console.warn(
    "Visual tests are skipped outside the pinned container. Run `npm run test:browser:docker` to compare screenshots.",
  );
}

export default defineConfig({
  testDir: "tests",
  outputDir: "test-results",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  ...(process.env.CI ? { workers: 2 } : {}),
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  snapshotPathTemplate: "{testDir}/visual/__screenshots__/{arg}-{projectName}{ext}",
  expect: {
    // No pixel may differ, except by what no one can see: processors round the colors of soft
    // edges differently, by one step of 255, so the same build can differ between runners (D45).
    toHaveScreenshot: { maxDiffPixels: 0, threshold: 0.01, animations: "disabled", caret: "hide" },
  },
  use: {
    baseURL: smokeUrl ?? local,
    trace: "retain-on-failure",
    reducedMotion: "reduce",
    locale: "en-US",
    timezoneId: "UTC",
    // The service worker has its own tests (e2e/pwa.spec.ts); elsewhere the stubs must see all.
    serviceWorkers: "block",
  },
  ...(smokeUrl
    ? {}
    : {
        webServer: {
          command: `npx vite preview --host 127.0.0.1 --port 4173 --strictPort --base ${base}`,
          url: local,
          reuseExistingServer: !process.env.CI,
          timeout: 60_000,
        },
      }),
  projects: [
    {
      name: "e2e",
      testMatch: "e2e/**/*.spec.ts",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "visual",
      testMatch: "visual/**/*.spec.ts",
      // Refuses to run outside the pinned container (contracts/checks.md).
      testIgnore: inDocker ? [] : ["**/*"],
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "a11y",
      testMatch: "a11y/**/*.spec.ts",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "keyboard",
      testMatch: "keyboard/**/*.spec.ts",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      // The published data; every other project needs a build with TEST_DATA=1 (D53).
      name: "published",
      testMatch: "published/**/*.spec.ts",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "smoke",
      testMatch: "smoke/**/*.spec.ts",
      testIgnore: smokeUrl ? [] : ["**/*"],
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
