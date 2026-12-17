// Visual references for "Find a trip" at phone width (specs/007-route-search FR-016, T035).
// Only inside the pinned container.
import type { ApiRoute } from "@contract";
import { browseTwoStopPair, expect, settle, stubApi, stubSearch, test } from "../browser";
import { apiFixture } from "../fixtures/committed";

test("the browse list at 360 px", async ({ page }) => {
  const litBos = apiFixture("routes/LIT-BOS.json") as ApiRoute;
  await stubSearch(page);
  await stubApi(page, (id) => (id === "LIT-BOS" ? { status: 200, body: litBos } : "hang"));
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./");
  const find = page.getByRole("region", { name: "Find a trip" });
  await find.getByRole("combobox", { name: "From" }).fill("Lit");
  await expect(
    page.getByRole("listbox", { name: "From suggestions" }).getByRole("option").first(),
  ).toBeVisible();
  await page.keyboard.press("Enter");
  await find.getByRole("combobox", { name: "To" }).fill("Bos");
  await expect(
    page.getByRole("listbox", { name: "To suggestions" }).getByRole("option").first(),
  ).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(find.getByRole("region", { name: /to Boston/ })).toBeVisible();
  await settle(page);
  await expect(find).toHaveScreenshot("search-browse-360.png");
});

test("a lookup with history at 360 px", async ({ page }) => {
  await stubSearch(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./check/?flights=DL1565,DL557&date=2026-03-14");
  const find = page.getByRole("region", { name: "Find a trip" });
  await expect(find.getByText(/History for March 2025:/).first()).toBeVisible();
  await settle(page);
  await expect(find).toHaveScreenshot("search-lookup-360.png");
});

test("two flights not covered together at 360 px (specs/008)", async ({ page }) => {
  await stubSearch(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./check/?flights=DL7031,DL7032");
  const find = page.getByRole("region", { name: "Find a trip" });
  await expect(find.getByText(/Similar connections at ATL/)).toBeVisible();
  await settle(page);
  await expect(find).toHaveScreenshot("search-not-covered-360.png");
});

test("a trip with two stops, opened, at 360 px (specs/010)", async ({ page }) => {
  await stubSearch(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./check/?flights=DL8201,DL8202,DL8203&date=2026-03-14");
  const find = page.getByRole("region", { name: "Find a trip" });
  await find.getByText("Connections and months").click();
  await expect(find.getByRole("table", { name: "The whole trip, by month" })).toBeVisible();
  await settle(page);
  await expect(find).toHaveScreenshot("search-two-stop-360.png");
});

test("three flights that are no covered trip at 360 px (specs/010)", async ({ page }) => {
  await stubSearch(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./check/?flights=DL8201,DL8212,DL8203");
  const find = page.getByRole("region", { name: "Find a trip" });
  await expect(find.getByRole("button", { name: "DL 8212 and DL 8203" })).toBeVisible();
  await settle(page);
  await expect(find).toHaveScreenshot("search-two-stop-uncovered-360.png");
});

test("a pair that only two-stop trips serve at 1280 px (specs/010)", async ({ page }) => {
  await stubSearch(page);
  const uncovered = apiFixture("errors/not-covered-SEA-MIA.json");
  await stubApi(page, () => ({ status: 404, body: uncovered }));
  await page.setViewportSize({ width: 1280, height: 900 });
  const { find } = await browseTwoStopPair(page);
  await expect(find.getByText(/No one-stop itinerary from Little Rock/)).toBeVisible();
  await settle(page);
  await expect(find).toHaveScreenshot("search-two-stop-pair-1280.png");
});
