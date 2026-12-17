// The tests' own example data: a fixed copy of showcase files, so naming a trip or a figure in
// a test does not tie it to the latest data refresh (specs/011 D53). What is published is
// checked by published.ts, published-data.test.ts and published/published.spec.ts.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { RouteFile, ShowcaseIndex, ShowcaseManifest } from "@contract";

// Vitest and Playwright run from web/.
export const showcaseDir = join(process.cwd(), "..", "shared", "test-cases", "showcase");

function read(path: string): unknown {
  return JSON.parse(readFileSync(join(showcaseDir, path), "utf8"));
}

/** Every showcase file in `dir`, keyed by its path below data/showcase/. */
export function filesIn(dir: string): Record<string, unknown> {
  const names = ["index.json", "landing.json", "manifest.json"];
  for (const name of readdirSync(join(dir, "routes"))) names.push(`routes/${name}`);
  return Object.fromEntries(
    names.map((name) => [name, JSON.parse(readFileSync(join(dir, name), "utf8")) as unknown]),
  );
}

/** Every file of the fixed examples, keyed by its path below data/showcase/. */
export const committedFiles = (): Record<string, unknown> => filesIn(showcaseDir);

export const committedIndex = (): ShowcaseIndex => read("index.json") as ShowcaseIndex;
export const committedLanding = (): RouteFile => read("landing.json") as RouteFile;
export const committedManifest = (): ShowcaseManifest => read("manifest.json") as ShowcaseManifest;

/** A deep copy that a test may change freely. */
export function clone<T>(value: T): T {
  return structuredClone(value);
}

/** Responses the API wrote for its fixture database (api/tests/fixtures/export_json.py). */
export const apiFixtureDir = join(process.cwd(), "tests", "fixtures", "api");

export function apiFixture(name: string): unknown {
  return JSON.parse(readFileSync(join(apiFixtureDir, name), "utf8"));
}
