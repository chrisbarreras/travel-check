// Shared Playwright fixture: no request may leave the local preview server (FR-022).
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test as base, expect, type Page } from "@playwright/test";

/** The local blank basemap every test uses instead of the real style (FR-016, research R5). */
const BLANK_STYLE = readFileSync(
  join(process.cwd(), "tests", "fixtures", "blank-style.json"),
  "utf8",
);

export const test = base.extend({
  page: async ({ page, baseURL }, use) => {
    const allowed = new URL(baseURL ?? "http://127.0.0.1:4173/").origin;
    // Lets the map tests read rendered features (research R6).
    await page.addInitScript(() => {
      window.__travelCheckTest = true;
      // No data service unless a test stands one in (stubApi), whatever the build's
      // VITE_API_BASE: nothing may leave the machine.
      window.__travelCheckApiBase = "";
    });
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      return url.origin === allowed ? route.continue() : route.abort("blockedbyclient");
    });
    await page.route("**/basemap-style.json", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: BLANK_STYLE }),
    );
    await use(page);
  },
});

export { expect };

/** Screen widths the layout is checked at (SC-009). */
export const WIDTHS = [320, 360, 768, 1280] as const;

/** Opens the page at a width and waits for the landing comparison. */
export async function openLanding(page: Page, width: number): Promise<void> {
  await page.setViewportSize({ width, height: 900 });
  await page.goto("./");
  await expect(landing(page)).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
}

/** The landing comparison's region. */
export function landing(page: Page) {
  return page.getByRole("region", { name: /^The example:/ });
}

/**
 * Waits until fonts are loaded and, if a map is on the page, until it has finished drawing,
 * so screenshots are taken of a still page.
 */
export async function settle(page: Page): Promise<void> {
  await page.evaluate(() => document.fonts.ready);
  if ((await page.locator("#map-area:not([hidden])").count()) > 0) {
    await page.waitForFunction(() => {
      const map = window.__travelCheckMap;
      return map?.loaded() === true && !map.isMoving();
    });
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => {
          const map = window.__travelCheckMap;
          if (!map) {
            resolve();
            return;
          }
          void map.once("idle", () => {
            resolve();
          });
          map.triggerRepaint();
        }),
    );
  }
}

/** The stand-in API's address in browser tests (specs/006 research R10). */
export const TEST_API = "https://api.test";

/**
 * Points the page at a stand-in API answered by `handle` (specs/006 research R10). Call
 * before `page.goto`. Requests to it are fulfilled locally; nothing leaves the machine.
 */
export async function stubApi(
  page: Page,
  handle: (routeId: string) => { status: number; body: unknown } | "hang",
): Promise<void> {
  await page.addInitScript((api) => {
    window.__travelCheckApiBase = api;
  }, TEST_API);
  await page.route(`${TEST_API}/v1/routes/*`, async (route) => {
    const id = new URL(route.request().url()).pathname.split("/").pop() ?? "";
    const answer = handle(id);
    if (answer === "hang") return; // never answered: a sleeping service
    await route.fulfill({
      status: answer.status,
      contentType: "application/json",
      headers: { "Access-Control-Allow-Origin": "*" },
      body: JSON.stringify(answer.body),
    });
  });
}

/**
 * The stand-in API's search endpoints (specs/007-route-search): airports and lookups answered
 * from tests/fixtures/api/, or by `lookup` when given. Call before `page.goto`.
 */
export async function stubSearch(
  page: Page,
  options: {
    lookup?: (query: string) => { status: number; body: unknown } | "hang";
  } = {},
): Promise<void> {
  await page.addInitScript((api) => {
    window.__travelCheckApiBase = api;
  }, TEST_API);
  const fixture = (name: string) =>
    readFileSync(join(process.cwd(), "tests", "fixtures", "api", name), "utf8");
  await page.route(`${TEST_API}/v1/airports`, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      headers: { "Access-Control-Allow-Origin": "*" },
      body: fixture("airports.json"),
    }),
  );
  // specs/008: a route's small samples and a pair's coverage, when the fixture has them.
  const fromFixture = (name: string) => async (route: import("@playwright/test").Route) => {
    try {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        headers: { "Access-Control-Allow-Origin": "*" },
        body: fixture(name),
      });
    } catch {
      await route.fulfill({ status: 404, body: "{}" });
    }
  };
  await page.route(`${TEST_API}/v1/routes/*/small-samples`, (route) => {
    const id = new URL(route.request().url()).pathname.split("/")[3] ?? "";
    return fromFixture(`small-samples/${id}.json`)(route);
  });
  await page.route(`${TEST_API}/v1/coverage/*`, (route) => {
    const pair = new URL(route.request().url()).pathname.split("/").pop() ?? "";
    return fromFixture(`coverage/${pair}.json`)(route);
  });
  // specs/010: trips with two stops.
  await page.route(`${TEST_API}/v1/two-stop/**`, (route) => {
    const url = new URL(route.request().url());
    const date = url.searchParams.get("date");
    const name = url.pathname.endsWith("/lookup")
      ? `lookup/${url.searchParams.get("flights") ?? ""}${date ? `@${date}` : ""}`
      : url.pathname.split("/v1/two-stop/")[1];
    return fromFixture(`two-stop/${name ?? ""}.json`)(route);
  });
  await page.route(`${TEST_API}/v1/lookup?*`, async (route) => {
    const url = new URL(route.request().url());
    const name = `${url.searchParams.get("flights") ?? ""}${
      url.searchParams.get("date") ? `@${url.searchParams.get("date") ?? ""}` : ""
    }`;
    const answer = options.lookup
      ? options.lookup(name)
      : { status: 200, body: JSON.parse(fixture(`lookup/${name}.json`)) as unknown };
    if (answer === "hang") return;
    await route.fulfill({
      status: answer.status,
      contentType: "application/json",
      headers: { "Access-Control-Allow-Origin": "*" },
      body: JSON.stringify(answer.body),
    });
  });
}

/** Browse from Little Rock to Anchorage, a pair with only two-stop trips (specs/010 US2). */
export async function browseTwoStopPair(page: Page) {
  await page.goto("./");
  const find = page.getByRole("region", { name: "Find a trip" });
  for (const [field, text] of [
    ["From", "Little Rock"],
    ["To", "Anchorage"],
  ] as const) {
    await find.getByRole("combobox", { name: field }).fill(text);
    await expect(
      page
        .getByRole("listbox", { name: `${field} suggestions` })
        .getByRole("option")
        .first(),
    ).toBeVisible();
    await page.keyboard.press("Enter");
  }
  const trips = find.getByRole("region", { name: "LIT to ANC: 1 covered trip with two stops" });
  await expect(trips).toBeVisible();
  return { find, trips };
}

/** Browse from LGA to Little Rock, a pair covered only in the other direction (specs/008 US4). */
export async function browseUncoveredPair(page: Page) {
  await page.goto("./");
  const find = page.getByRole("region", { name: "Find a trip" });
  await find.getByRole("combobox", { name: "From" }).fill("LGA");
  await expect(
    page.getByRole("listbox", { name: "From suggestions" }).getByRole("option").first(),
  ).toBeVisible();
  await page.keyboard.press("Enter");
  await find.getByRole("combobox", { name: "To" }).fill("Little Rock");
  const link = find.getByRole("link", { name: /Little Rock \(LIT\) to New York \(LGA\)/ });
  await expect(link).toBeVisible();
  return { find, link };
}

/** Opens the page as a device that goes offline with a saved copy, and that the browser offers
 * to install (specs/009 US1, US3), without a service worker. */
export async function openOfflineWithInstall(page: Page, width: number): Promise<void> {
  await openLanding(page, width);
  await page.evaluate(() => {
    Object.defineProperty(navigator, "onLine", { configurable: true, value: false });
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { controller: {} },
    });
  });
  await page.evaluate(async () => {
    // A complete copy of this page's data, as the worker would save it.
    const used = performance.getEntriesByType("resource").map((e) => e.name);
    const copy = await caches.open("travel-check-copy-test");
    const data = used.find((u) => u.includes("data/showcase/index.json")) ?? "";
    await copy.put(data, new Response("{}"));
    await copy.put(new URL("../../index.html", data), new Response(""));
  });
  await page.evaluate(() => {
    window.dispatchEvent(new Event("offline"));
    window.dispatchEvent(
      Object.assign(new Event("beforeinstallprompt"), { prompt: () => Promise.resolve() }),
    );
  });
  await expect(page.getByText("The example routes work from the copy saved")).toBeVisible();
  await expect(page.getByRole("button", { name: "Install the app" })).toBeVisible();
}
