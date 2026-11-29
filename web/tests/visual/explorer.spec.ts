// Visual references for the explorer (FR-015). Only inside the pinned container.
import { expect, settle, stubApi, test } from "../browser";
import { apiFixture } from "../fixtures/committed";

test("a route with a selected itinerary at 1280 px", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("./?route=MCO-LAS");
  await page
    .getByRole("region", { name: /Itineraries, by departure time/ })
    .getByRole("button")
    .nth(2)
    .click();
  await settle(page);
  await expect(page).toHaveScreenshot("explorer-selected-1280.png", {
    fullPage: true,
    mask: [page.locator("#map-area")],
  });
});

test("a route at 360 px with the map shown", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./?route=HNL-BOS");
  await page.getByRole("button", { name: "Show map" }).click();
  await settle(page);
  await expect(page).toHaveScreenshot("explorer-map-360.png", {
    fullPage: true,
    mask: [page.locator("#map-area")],
  });
});
// The map's drawing is masked in screenshots: the software renderer can shift it by a pixel
// between runs, and the map is checked through its rendered features in tests/e2e/explorer.spec.ts.

test("a selected itinerary at 360 px", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./?route=LAX-DCA");
  await page
    .getByRole("region", { name: /Itineraries, by departure time/ })
    .getByRole("button")
    .first()
    .click();
  await settle(page);
  await expect(page).toHaveScreenshot("explorer-selected-360.png", { fullPage: true });
});

test("a route with nothing selected at 1280 px", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("./?route=SJC-ATL");
  await settle(page);
  await expect(page).toHaveScreenshot("explorer-route-1280.png", {
    fullPage: true,
    mask: [page.locator("#map-area")],
  });
});

test("the method view at 360 px", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./?view=method");
  await expect(page.getByRole("heading", { name: "How the numbers work" })).toBeVisible();
  await settle(page);
  await expect(page).toHaveScreenshot("method-360.png", { fullPage: true });
});

// The route messages (specs/006 FR-017, FR-018; review round 1). The stand-in API answers
// "unavailable" at once with a 500, so no clock is needed.
for (const width of [360, 1280]) {
  test(`route messages at ${String(width)} px`, async ({ page }) => {
    await stubApi(page, (id) =>
      id === "LGA-LIT"
        ? { status: 404, body: apiFixture("errors/reverse-LGA-LIT.json") }
        : { status: 500, body: { error: "starting", message: "x" } },
    );
    await page.setViewportSize({ width, height: 800 });
    for (const [search, name] of [
      ["./?route=LGA-LIT", "reverse"],
      ["./?route=ZZZ-YYY", "unavailable"],
      ["./?route=ZZZYYY", "not-covered"],
    ] as const) {
      await page.goto(search);
      await expect(page.getByRole("alert")).toBeVisible();
      // The picker gains the address's route as an option; let its layout settle first.
      await expect(page.getByLabel("Route", { exact: true })).toHaveValue(
        new URL(search, "http://x").searchParams.get("route") ?? "",
      );
      await page.evaluate(
        () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
      );
      await settle(page);
      await expect(page).toHaveScreenshot(`route-${name}-${String(width)}.png`, {
        fullPage: true,
        // The native select redraws its text a pixel apart when the address's route is
        // inserted as an option; its content is checked by the component and e2e tests.
        mask: [page.locator("#route-picker")],
      });
    }
  });
}

// Without a data service, as the live site is until the API is set up (review round 5).
for (const width of [360, 1280]) {
  test(`examples-only message at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("./?route=ATL-BOS");
    await expect(page.getByRole("alert")).toContainText("Only the example routes");
    await expect(page.getByLabel("Route", { exact: true })).toHaveValue("ATL-BOS");
    await settle(page);
    await expect(page).toHaveScreenshot(`route-examples-only-${String(width)}.png`, {
      fullPage: true,
      mask: [page.locator("#route-picker")],
    });
  });
}
