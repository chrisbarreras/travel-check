// Automated accessibility rules at WCAG 2.2 AA (FR-020, SC-004).
import AxeBuilder from "@axe-core/playwright";
import type { ApiRoute } from "@contract";
import {
  browseUncoveredPair,
  expect,
  openLanding,
  openOfflineWithInstall,
  stubApi,
  browseTwoStopPair,
  stubSearch,
  test,
  TEST_API,
} from "../browser";
import { apiFixture } from "../fixtures/committed";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

for (const width of [360, 1280]) {
  test(`landing page at ${String(width)} px has no violations`, async ({ page }) => {
    await openLanding(page, width);
    // Open every definition so their contents are checked too.
    for (const summary of await page.locator("details > summary").all()) await summary.click();
    const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
    expect(results.violations).toEqual([]);
  });
}

test("error state has no violations", async ({ page }) => {
  await page.route("**/data/showcase/landing.json*", (route) =>
    route.fulfill({ status: 404, body: "not found" }),
  );
  await page.goto("./");
  await expect(page.getByText("This example could not be loaded")).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(results.violations).toEqual([]);
});

for (const width of [360, 1280]) {
  test(`a route with a selected itinerary at ${String(width)} px has no violations`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./?route=MCO-LAS");
    const list = page.getByRole("region", { name: /Itineraries, by departure time/ });
    await list.getByRole("button").nth(2).click();
    await expect(page.getByRole("article")).toBeVisible();
    if (width < 768) await page.getByRole("button", { name: "Show map" }).click();
    await page.waitForFunction(() => window.__travelCheckMap?.loaded() === true);
    // Open every definition so their contents are checked too.
    await page.evaluate(() => {
      for (const d of document.querySelectorAll("details")) d.open = true;
    });
    const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
    expect(results.violations).toEqual([]);
  });
}

for (const width of [360, 1280]) {
  test(`a selected itinerary's slider and panels at ${String(width)} px have no violations`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./?route=LIT-LGA&itinerary=LIT-ATL-LGA%3ADL1238%2BDL1700&transfer=60");
    await expect(page.getByRole("slider")).toBeVisible();
    await page.evaluate(() => {
      for (const d of document.querySelectorAll("details")) d.open = true;
    });
    const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
    expect(results.violations).toEqual([]);
  });
}

test("the method view has no violations", async ({ page }) => {
  await page.goto("./?view=method");
  await expect(page.getByRole("heading", { name: "How the numbers work" })).toBeVisible();
  const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  expect(results.violations).toEqual([]);
});

// Routes from the API and their messages (specs/006 FR-023).
const API_ROUTE = apiFixture("routes/LIT-BOS.json") as ApiRoute;

for (const width of [360, 1280]) {
  test(`a route from the API with a selected itinerary at ${String(width)} px has no violations`, async ({
    page,
  }) => {
    await stubApi(page, () => ({ status: 200, body: API_ROUTE }));
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./?route=LIT-BOS");
    const list = page.getByRole("region", { name: /Itineraries, by departure time/ });
    await list.getByRole("button").first().click();
    await expect(page.getByRole("article")).toBeVisible();
    await page.evaluate(() => {
      for (const d of document.querySelectorAll("details")) d.open = true;
    });
    const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
    expect(results.violations).toEqual([]);
  });

  test(`the route messages at ${String(width)} px have no violations`, async ({ page }) => {
    await page.clock.install();
    await stubApi(page, (id) =>
      id === "LGA-LIT"
        ? { status: 404, body: apiFixture("errors/reverse-LGA-LIT.json") }
        : id === "SEA-MIA"
          ? { status: 404, body: apiFixture("errors/not-covered-SEA-MIA.json") }
          : "hang",
    );
    await page.setViewportSize({ width, height: 900 });
    for (const [search, text] of [
      ["./?route=LGA-LIT", "Only the other direction has covered one-stop itineraries"],
      ["./?route=SEA-MIA", "No one-stop itinerary on this route is covered"],
    ] as const) {
      await page.goto(search);
      await expect(page.getByRole("alert")).toContainText(text);
      expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    }
    await page.unroute(`${TEST_API}/v1/routes/*`);
    await page.route(`${TEST_API}/v1/routes/*`, (route) =>
      route.fulfill({
        status: 500,
        contentType: "application/json",
        headers: { "Access-Control-Allow-Origin": "*" },
        body: JSON.stringify({ error: "starting", message: "x" }),
      }),
    );
    await page.goto("./?route=LIT-BOS");
    await expect(page.getByRole("alert")).toContainText("unavailable right now");
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    await page.unroute(`${TEST_API}/v1/routes/*`);
    await page.route(`${TEST_API}/v1/routes/*`, () => undefined); // never answered: waking
    const asked = page.waitForRequest((r) => r.url().startsWith(TEST_API));
    await page.goto("./?route=LIT-BOS");
    await asked;
    await page.clock.fastForward(1_000);
    await expect(page.getByText("Waking the data service")).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
  });
}

for (const width of [360, 1280]) {
  test(`the examples-only message at ${String(width)} px has no violations`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./?route=ATL-BOS");
    await expect(page.getByRole("alert")).toContainText("Only the example routes");
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
  });
}

// Search (specs/007-route-search FR-016, SC-006).
for (const width of [360, 1280]) {
  test(`the browse list and its filters at ${String(width)} px have no violations`, async ({
    page,
  }) => {
    const litBos = apiFixture("routes/LIT-BOS.json") as ApiRoute;
    await stubSearch(page);
    await stubApi(page, (id) => (id === "LIT-BOS" ? { status: 200, body: litBos } : "hang"));
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./");
    const find = page.getByRole("region", { name: "Find a trip" });
    await find.getByRole("combobox", { name: "From" }).fill("Lit");
    await expect(find.getByRole("option").first()).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    await page.keyboard.press("Enter");
    await find.getByRole("combobox", { name: "To" }).fill("Bos");
    await expect(
      page.getByRole("listbox", { name: "To suggestions" }).getByRole("option").first(),
    ).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(find.getByRole("region", { name: /to Boston/ })).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    // A date outside the period: each row's month history (review round 2).
    await find.getByLabel("Date").fill("2026-03-14");
    await expect(find.getByText(/not a forecast/)).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
  });

  for (const [name, text] of [
    ["found with history", "DL1565 DL557 March 14, 2026"],
    ["not in the data", "AF3584 DL557"],
    ["no covered connection", "DL4444 DL557"],
    ["unreadable", "nothing here"],
    ["no covered trip that day", "DL8001 DL8002 2025-04-27"],
    ["not covered, with the hub figure and records (specs/008)", "DL7031 DL7032"],
    ["a thin flight record (specs/008)", "DL7051"],
  ] as const) {
    test(`the lookup result "${name}" at ${String(width)} px has no violations`, async ({
      page,
    }) => {
      await stubSearch(page);
      await page.setViewportSize({ width, height: 900 });
      await page.goto("./");
      const find = page.getByRole("region", { name: "Find a trip" });
      await find.getByRole("tab", { name: "By flight numbers" }).click();
      await find.getByLabel(/Flight numbers, or text/).fill(text);
      await find.getByRole("button", { name: "Find" }).click();
      await expect(find.locator(".lookup-message").first()).toBeVisible();
      expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    });
  }
}

for (const width of [360, 1280]) {
  test(`search waking and unavailable at ${String(width)} px have no violations`, async ({
    page,
  }) => {
    await page.clock.install();
    await stubSearch(page, { lookup: () => "hang" });
    await page.setViewportSize({ width, height: 900 });
    await page.goto("./");
    const find = page.getByRole("region", { name: "Find a trip" });
    await find.getByRole("tab", { name: "By flight numbers" }).click();
    await find.getByLabel(/Flight numbers, or text/).fill("DL1565 DL557");
    await find.getByRole("button", { name: "Find" }).click();
    await page.clock.runFor(1_500);
    await expect(find.getByText(/Waking the data service/)).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    await page.clock.runFor(95_000);
    await expect(find.getByRole("button", { name: "Retry" })).toBeVisible();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
  });
}

for (const width of [360, 1280]) {
  test(`an uncovered pair in browse at ${String(width)} px has no violations (specs/008 US4)`, async ({
    page,
  }) => {
    await stubSearch(page);
    await page.setViewportSize({ width, height: 900 });
    await browseUncoveredPair(page);
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
  });
}

for (const width of [320, 1280]) {
  test(`the offline notice and the install button at ${String(width)} px have no violations`, async ({
    page,
  }) => {
    await openOfflineWithInstall(page, width);
    const results = await new AxeBuilder({ page }).withTags(TAGS).analyze();
    expect(results.violations).toEqual([]);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
    const size = await page.getByRole("button", { name: "Install the app" }).boundingBox();
    expect(size?.height).toBeGreaterThanOrEqual(44);
  });
}

// Trips with two stops (specs/010 FR-015).
for (const width of [320, 1280]) {
  for (const [name, flights] of [
    ["found", "DL8203,DL8202,DL8201"],
    ["found with history", "DL8201,DL8202,DL8203&date=2026-03-14"],
    ["not a covered trip", "DL8201,DL8212,DL8203"],
    ["too few days", "DL8231,DL8232,DL8233"],
  ] as const) {
    test(`three flights, "${name}", at ${String(width)} px have no violations`, async ({
      page,
    }) => {
      await stubSearch(page);
      await page.setViewportSize({ width, height: 900 });
      await page.goto(`./check/?flights=${flights}`);
      const find = page.getByRole("region", { name: "Find a trip" });
      await expect(find.locator(".lookup-message")).toBeVisible();
      for (const d of await find.locator("details").all()) await d.locator("summary").click();
      expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
    });
  }

  test(`a pair's two-stop trips at ${String(width)} px have no violations`, async ({ page }) => {
    await stubSearch(page);
    await page.setViewportSize({ width, height: 900 });
    const { trips } = await browseTwoStopPair(page);
    await trips.getByText("Connections and months").click();
    expect((await new AxeBuilder({ page }).withTags(TAGS).analyze()).violations).toEqual([]);
  });
}
