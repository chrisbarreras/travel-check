/// <reference types="vitest/config" />
import { copyFileSync, cpSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";
import { dataVersion, pwa } from "./build/pwa.ts";

const contract = fileURLToPath(new URL("../shared/types/showcase.ts", import.meta.url));
// `TEST_DATA=1` builds with the tests' fixed examples instead of the published ones, which
// change with every data refresh (specs/011 D53). scripts/check-data-copy.mjs reads it too.
const showcase = fileURLToPath(
  new URL(
    process.env.TEST_DATA === "1" ? "../shared/test-cases/showcase" : "../site-data/showcase",
    import.meta.url,
  ),
);

/** Copies the showcase files into the build unchanged (FR-016; research R4). */
function copyShowcase(): Plugin {
  let outDir = "dist";
  return {
    name: "copy-showcase",
    apply: "build",
    configResolved(config) {
      outDir = config.build.outDir;
    },
    closeBundle() {
      cpSync(showcase, `${outDir}/data/showcase`, { recursive: true });
    },
  };
}

/**
 * Writes `check/index.html`, a copy of the app shell, so `/check?flights=…` loads the app on a
 * static host without a single-page fallback (specs/007-route-search research R7, decision D10).
 */
function checkShell(): Plugin {
  let outDir = "dist";
  return {
    name: "check-shell",
    apply: "build",
    configResolved(config) {
      outDir = config.build.outDir;
    },
    closeBundle() {
      mkdirSync(`${outDir}/check`, { recursive: true });
      copyFileSync(`${outDir}/index.html`, `${outDir}/check/index.html`);
    },
  };
}

/** Part of every data file's address, so a page only ever meets its own build's data. */
const version = dataVersion(showcase);
/** The way to remove the offline copy from every browser (specs/009 FR-019). */
const offline = process.env.OFFLINE_COPY !== "off";

export default defineConfig({
  base: process.env.GITHUB_PAGES === "1" ? "/travel-check/" : "/",
  define: {
    "import.meta.env.VITE_DATA_VERSION": JSON.stringify(version),
  },
  plugins: [
    react(),
    copyShowcase(),
    checkShell(),
    pwa({ version, offline, androidCerts: process.env.ANDROID_CERT_SHA256 ?? "" }),
  ],
  resolve: { alias: { "@contract": contract } },
  build: { target: "es2022", sourcemap: false },
  preview: { port: 4173, strictPort: true },
  test: {
    environment: "jsdom",
    include: ["tests/unit/**/*.test.ts", "tests/component/**/*.test.tsx"],
    setupFiles: ["tests/setup.ts"],
    restoreMocks: true,
  },
});
