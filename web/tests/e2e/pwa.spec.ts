// The offline copy, sharing and installing in a real browser, with the built service worker
// (specs/009-installable-app US1 to US3, contracts/worker.md, contracts/ui.md).
import { test as base, expect, type BrowserContext, type Page } from "@playwright/test";
import type { RouteFile } from "@contract";
import { bundleWorker } from "../../build/pwa.ts";
import { committedFiles, committedIndex } from "../fixtures/committed";
import { EXPECTED } from "../fixtures/landing-expected";
import { type SiteServer, startSite, untilSaved } from "../site-server";

const index = committedIndex();
const files = committedFiles();

const test = base.extend<{ site: SiteServer }>({
  // eslint-disable-next-line no-empty-pattern -- Playwright requires the pattern.
  site: async ({}, use) => {
    const site = await startSite();
    await use(site);
    await site.close();
  },
  page: async ({ page, site }, use) => {
    await page.addInitScript((api) => {
      window.__travelCheckTest = true;
      window.__travelCheckApiBase = api;
    }, new URL("/api", site.url).href);
    await use(page);
  },
});
// A build with OFFLINE_COPY=off has no offline part to test (FR-019).
test.skip(process.env.OFFLINE_COPY === "off", "built without the offline copy");
test.use({
  serviceWorkers: "allow",
  viewport: { width: 1280, height: 900 },
  // Nothing may leave the machine, whoever asks: the page or the service worker.
  launchOptions: { args: ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"] },
});

const notice = (page: Page) => page.getByText("You are offline.");
const findTrip = (page: Page) => page.getByRole("region", { name: "Find a trip" });
const list = (page: Page) => page.getByRole("region", { name: /Itineraries, by departure time/ });

/** Opens the site and waits until its copy is complete and in use. */
async function visit(page: Page, site: SiteServer): Promise<void> {
  await page.goto(site.url);
  await untilSaved(page);
}

const copies = (page: Page) =>
  page.evaluate(async () =>
    (await caches.keys()).filter((n) => n.startsWith("travel-check-copy-")),
  );

/** Posts the share form as a phone does when text is shared to the installed app. */
async function share(page: Page, site: SiteServer, fields: Record<string, string>) {
  await page.evaluate(
    ({ action, values }) => {
      const form = document.createElement("form");
      form.method = "POST";
      form.enctype = "multipart/form-data";
      form.action = action;
      for (const [name, value] of Object.entries(values)) {
        const field = document.createElement("textarea");
        field.name = name;
        field.value = value;
        form.append(field);
      }
      document.body.append(form);
      form.submit();
    },
    { action: `${site.url}share`, values: fields },
  );
}

test.describe("offline (US1)", () => {
  test("the example opens with the same figures, and says it is offline", async ({
    page,
    site,
    context,
  }) => {
    await visit(page, site);
    await expect(notice(page)).toHaveCount(0);
    await context.setOffline(true);
    await page.reload();
    const example = page.getByRole("region", { name: /^The example:/ });
    await expect(example).toContainText(EXPECTED.comparison);
    for (const text of EXPECTED.a)
      await expect(example.getByRole("article").nth(0)).toContainText(text);
    for (const text of EXPECTED.b)
      await expect(example.getByRole("article").nth(1)).toContainText(text);
    await expect(notice(page)).toContainText("The example routes work from the copy saved");
    await expect(page.getByRole("contentinfo")).toContainText("Data built");
    // The connection returns without a reload.
    await context.setOffline(false);
    await expect(notice(page)).toHaveCount(0);
  });

  test("every example route opens in under a second, with its map paths (SC-001)", async ({
    page,
    site,
    context,
  }) => {
    await visit(page, site);
    await context.setOffline(true);
    await page.reload();
    for (const { route_id: id } of index.routes) {
      const route = files[`routes/${id}.json`] as RouteFile;
      const started = Date.now();
      await page.getByLabel("Route").selectOption(id);
      await expect(list(page).getByRole("button")).toHaveCount(route.itineraries.length);
      expect(Date.now() - started, id).toBeLessThan(1_000);
      const ids = route.itineraries.map((i) => i.itinerary_id);
      await expect(list(page).locator(`[data-itinerary="${ids[0] ?? ""}"]`)).toBeVisible();
      await expect
        .poll(() =>
          page.evaluate(
            () =>
              new Set(
                window.__travelCheckMap
                  ?.queryRenderedFeatures({ layers: ["paths-other", "paths-selected"] })
                  .map((f) => (f.properties as { itinerary_id: string }).itinerary_id),
              ).size,
          ),
        )
        .toBe(route.itineraries.length);
    }
  });

  test("the method view and a /check address open too", async ({ page, site, context }) => {
    await visit(page, site);
    await context.setOffline(true);
    await page.goto(`${site.url}?view=method`);
    await expect(page.getByRole("heading", { name: "How the numbers work" })).toBeVisible();
    const started = Date.now();
    await page.goto(`${site.url}check?flights=DL3080,DL524`);
    await expect(
      findTrip(page).getByText(
        "Searching all routes needs a connection. Searching the example routes only.",
      ),
    ).toBeVisible();
    await expect(findTrip(page).getByRole("button", { name: /LIT to LGA/ })).toBeVisible();
    expect(Date.now() - started).toBeLessThan(3_000); // SC-003, with the page's own opening
    await expect(page.getByText(/Waking the data service/)).toHaveCount(0);
  });

  test("a route outside the examples says at once that it needs a connection", async ({
    page,
    site,
    context,
  }) => {
    await visit(page, site);
    await context.setOffline(true);
    await page.goto(`${site.url}?route=LIT-BOS`);
    const alert = page.getByRole("alert");
    await expect(alert).toContainText("This route needs a connection", { timeout: 2_000 });
    await expect(page.getByText(/Waking the data service/)).toHaveCount(0);
    await alert.getByRole("button", { name: "Back to the example" }).click();
    await expect(list(page)).toBeVisible();
  });

  test("without a saved copy the notice does not claim one", async ({ page, site, context }) => {
    // A file of the copy is damaged, so none of it is kept (FR-003).
    site.replace("data/showcase/routes/LIT-LGA.json", (s) => `${s} `);
    await page.goto(site.url);
    await expect(list(page)).toBeVisible();
    await expect
      .poll(() => site.requests.filter((r) => r.line.includes("sw.js")).length)
      .toBeGreaterThan(0);
    await page.waitForFunction(
      async () => (await navigator.serviceWorker.getRegistration())?.installing == null,
    );
    expect(await copies(page)).toEqual([]);
    await context.setOffline(true);
    await expect(notice(page)).toHaveText(
      "You are offline. Search and other routes need a connection.",
    );
  });

  test("a visitor online gets the new version, and the saved one when the site fails", async ({
    page,
    site,
  }) => {
    await visit(page, site);
    site.replace("index.html", (s) =>
      s.replace("<title>Travel Check</title>", "<title>New</title>"),
    );
    await page.reload();
    await expect(page).toHaveTitle("New");
    site.pages.answer = 503;
    await page.reload();
    await expect(page).toHaveTitle("Travel Check");
    await expect(list(page)).toBeVisible();
    site.pages.answer = "silent";
    const started = Date.now();
    await page.reload();
    await expect(list(page)).toBeVisible();
    expect(Date.now() - started).toBeGreaterThan(3_900);
    await expect(page).toHaveTitle("Travel Check");
  });
});

test("OFFLINE_COPY=off removes the copy and the worker on the next visit (FR-019)", async ({
  page,
  site,
}) => {
  await visit(page, site);
  const removal = await bundleWorker("remove.ts");
  site.replace("sw.js", () => removal);
  await page.goto(site.url); // the browser asks for sw.js again when a page opens
  await page.evaluate(async () => {
    await (await navigator.serviceWorker.getRegistration())?.update();
  });
  await expect.poll(() => copies(page)).toEqual([]);
  await expect
    .poll(() =>
      page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length),
    )
    .toBe(0);
});

test.describe("a share from another app (US2)", () => {
  const PRIVATE = "Passenger: ANN EXAMPLE, confirmation QXZ7PL";
  const TEXT = `${PRIVATE}\nDELTA 1565 DEPART LIT 6:00AM\nDELTA 557 DEPART ATL 9:30AM`;

  const stored = (context: BrowserContext, site: SiteServer) =>
    context.newPage().then(async (other) => {
      await other.goto(new URL("/api", site.url).href); // same storage, without the app
      const names = await other.evaluate(() => caches.keys());
      await other.close();
      return names.includes("travel-check-share");
    });

  test("fills the paste box, looks it up, and never leaves the device", async ({
    page,
    site,
    context,
  }) => {
    await visit(page, site);
    site.requests.length = 0;
    await share(page, site, { title: "Your trip", text: TEXT, url: "" });
    await expect(findTrip(page).getByRole("tab", { name: "By flight numbers" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await expect(findTrip(page).getByLabel(/Flight numbers, or text/)).toHaveValue(
      `Your trip\n${TEXT}`,
    );
    await expect(findTrip(page).getByText("Read: DL 1565, DL 557")).toBeVisible();
    await expect(
      findTrip(page)
        .getByRole("button", { name: /LIT to LGA/ })
        .first(),
    ).toBeVisible();
    expect(new URL(page.url()).pathname).toMatch(/\/check\/$/);
    expect(new URL(page.url()).search).toBe("?flights=DL1565,DL557");

    const sent = site.requests.map((r) => `${r.line}\n${r.body}`);
    expect(sent.filter((r) => r.startsWith("POST"))).toEqual([]);
    expect(sent.filter((r) => /ANN|QXZ7PL|Your/i.test(decodeURIComponent(r)))).toEqual([]);
    expect(sent.some((r) => r.startsWith("GET /api/v1/lookup?flights=DL1565"))).toBe(true);
    expect(await stored(context, site)).toBe(false);

    await page.reload();
    await expect(findTrip(page).getByText("Read: DL 1565, DL 557")).toBeVisible();
    await expect(findTrip(page).getByLabel(/Flight numbers, or text/)).toHaveValue(
      "DL 1565, DL 557",
    );
  });

  test("without a flight number, keeps the text in the box and says so", async ({ page, site }) => {
    await visit(page, site);
    await share(page, site, { text: "See you at the gate", url: "" });
    await expect(findTrip(page).getByText(/No flight number found/)).toBeVisible();
    await expect(findTrip(page).getByLabel(/Flight numbers, or text/)).toHaveValue(
      "See you at the gate",
    );
    expect(page.url()).toBe(site.url);
    await page.reload();
    await expect(list(page)).toBeVisible();
    await expect(findTrip(page).getByRole("tab", { name: "By airports" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  test("works offline, over the example routes", async ({ page, site, context }) => {
    await visit(page, site);
    await context.setOffline(true);
    await share(page, site, { text: "DL 3080 then DL 524" });
    await expect(findTrip(page).getByRole("button", { name: /LIT to LGA/ })).toBeVisible();
  });
});

test("the browser finds nothing missing for installation (US3, SC-005)", async ({
  page,
  site,
  context,
}) => {
  await visit(page, site);
  const cdp = await context.newCDPSession(page);
  const manifest = await cdp.send("Page.getAppManifest");
  expect(manifest.errors).toEqual([]);
  expect(manifest.url).toBe(`${site.url}manifest.webmanifest`);
  const { installabilityErrors } = await cdp.send("Page.getInstallabilityErrors");
  // A test browser runs in a private window, where browsers never offer installation.
  expect(installabilityErrors.map((e) => e.errorId).filter((e) => e !== "in-incognito")).toEqual(
    [],
  );
});
