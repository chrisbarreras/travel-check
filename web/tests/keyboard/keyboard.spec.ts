// Scripted keyboard use (FR-010, SC-004): every control is reached in order, shows a visible
// focus outline, and works with the keyboard.
import type { ApiRoute } from "@contract";
import {
  browseUncoveredPair,
  expect,
  openLanding,
  openOfflineWithInstall,
  settle,
  stubApi,
  stubSearch,
  test,
} from "../browser";
import { apiFixture } from "../fixtures/committed";

/** Names of the focusable controls, in document order. */
async function focusableInOrder(page: import("@playwright/test").Page): Promise<string[]> {
  return page.evaluate(() =>
    [
      ...document.querySelectorAll(
        'a[href], summary, button, input, select, textarea, [tabindex]:not([tabindex="-1"])',
      ),
    ]
      // A roving tabindex (the inactive tab of a tab list) is reached by arrow keys, not Tab.
      .filter((el) => el.checkVisibility() && (el as HTMLElement).tabIndex >= 0)
      .map((el) => el.textContent.trim()),
  );
}

async function focused(page: import("@playwright/test").Page) {
  return page.evaluate(() => {
    const el = document.activeElement;
    if (!(el instanceof HTMLElement)) return null;
    const style = getComputedStyle(el);
    return {
      text: el.textContent.trim(),
      outline: style.outlineStyle === "none" ? 0 : parseFloat(style.outlineWidth),
    };
  });
}

test("Tab reaches every control in order with a visible 3 px outline", async ({ page }) => {
  await openLanding(page, 1280);
  // The map canvas becomes focusable once the map has loaded.
  await settle(page);
  // Open every definition (Enter and Space on a summary are tested below), so the links
  // inside them are walked too.
  await page.evaluate(() => {
    for (const d of document.querySelectorAll("details")) d.open = true;
  });
  await expect(page.locator("details:not([open])")).toHaveCount(0);
  const expected = await focusableInOrder(page);
  // Landing comparison 5, list 4, timeline 1.
  expect(expected.filter((name) => name.startsWith("How this is computed"))).toHaveLength(10);
  // Start the walk from the top of the document, as a keyboard user arriving on the page.
  await page.mouse.click(1, 1);
  const seen: string[] = [];
  for (let i = 0; i < expected.length; i++) {
    await page.keyboard.press("Tab");
    const now = await focused(page);
    expect(now, `step ${String(i)}`).not.toBeNull();
    expect(now?.outline, now?.text).toBeGreaterThanOrEqual(3);
    seen.push(now?.text ?? "");
  }
  expect(seen).toEqual(expected);

  // Shift+Tab walks back through the same order.
  const back: string[] = [];
  for (let i = 0; i < expected.length - 1; i++) {
    await page.keyboard.press("Shift+Tab");
    back.push((await focused(page))?.text ?? "");
  }
  expect(back).toEqual(expected.slice(0, -1).reverse());
});

test("Enter and Space open and close a definition", async ({ page }) => {
  await openLanding(page, 360);
  const summary = page.locator("details > summary").first();
  const details = page.locator("details").first();
  await summary.focus();
  await page.keyboard.press("Enter");
  await expect(details).toHaveAttribute("open", "");
  await page.keyboard.press("Space");
  await expect(details).not.toHaveAttribute("open", "");
});

test("the explorer works by keyboard alone (US3)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("./");
  await expect(page.getByRole("region", { name: /^The example:/ })).toBeVisible();
  // Choose a route with the keyboard.
  await page.getByLabel("Route").focus();
  await page.keyboard.press("ArrowDown");
  const routeId = await page.getByLabel("Route").inputValue();
  await expect(page).toHaveURL(new RegExp(`route=${routeId}`));
  // Select from the list with Enter, then from the timeline with Space.
  const list = page.getByRole("region", { name: /Itineraries, by departure time/ });
  const card = list.getByRole("button").first();
  await card.focus();
  await page.keyboard.press("Enter");
  await expect(card).toHaveAttribute("aria-pressed", "true");
  const row = page.getByRole("region", { name: "Timeline" }).getByRole("button").last();
  await row.focus();
  await page.keyboard.press("Space");
  await expect(row).toHaveAttribute("aria-pressed", "true");
  const id = await row.getAttribute("data-itinerary");
  await expect(list.locator(`[data-itinerary="${String(id)}"]`)).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  // The selection is announced.
  await expect(page.locator('p.visually-hidden[aria-live="polite"]')).toContainText("Selected:");
});

test("the method view is reached and left by keyboard (FR-010)", async ({ page }) => {
  await page.goto("./");
  await expect(page.getByRole("region", { name: /^The example:/ })).toBeVisible();
  await page.mouse.click(1, 1);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "How the numbers work" }).first()).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "How the numbers work" })).toBeVisible();
  const back = page.getByRole("link", { name: "Back to the explorer" });
  await back.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: /^The example:/ })).toBeVisible();
});

test("the slider and a faster alternative work by keyboard (US1, US3)", async ({ page }) => {
  // COS-DEN-LGA:UA0730+UA0958 has a faster alternative published on its route.
  await page.goto("./?route=COS-LGA&itinerary=COS-DEN-LGA%3AUA0730%2BUA0958");
  const slider = page.getByRole("slider");
  await expect(slider).toBeVisible();
  await slider.focus();
  await page.keyboard.press("ArrowRight");
  await expect(slider).toHaveValue("35");
  await page.keyboard.press("ArrowLeft");
  await expect(slider).toHaveValue("30");
  const faster = page.getByRole("region", { name: "Faster, just as reliable" });
  const button = faster.getByRole("button").first();
  const target = await button.evaluate((b) => b.closest("li")?.getAttribute("data-alternative"));
  await button.focus();
  await page.keyboard.press("Enter");
  await expect
    .poll(() => new URL(page.url()).searchParams.get("itinerary"))
    .toBe("COS-DEN-LGA:UA0530+UA0810");
  expect(target).toBe("COS-DEN-LGA:UA0530+UA0810");
  // The chosen button is gone; focus moves to the new details, not the top of the page.
  await expect
    .poll(() => page.evaluate(() => document.activeElement?.classList.contains("detail-slot")))
    .toBe(true);
});

test("every control on a selected itinerary shows a 3 px focus outline", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("./?route=COS-LGA&itinerary=COS-DEN-LGA%3AUA0730%2BUA0958");
  await expect(page.getByRole("slider")).toBeVisible();
  await settle(page);
  await page.evaluate(() => {
    for (const d of document.querySelectorAll("details")) d.open = true;
  });
  const count = (await focusableInOrder(page)).length;
  expect(count).toBeGreaterThan(40);
  await page.mouse.click(1, 1);
  const missing: string[] = [];
  for (let i = 0; i < count; i++) {
    await page.keyboard.press("Tab");
    const now = await focused(page);
    if (now && now.outline < 3) missing.push(now.text.slice(0, 40));
  }
  expect(missing).toEqual([]);
});

test("the route messages work by keyboard, with a 3 px outline (specs/006 FR-023)", async ({
  page,
}) => {
  const reverse = apiFixture("errors/reverse-LGA-LIT.json");
  await stubApi(page, () => ({ status: 404, body: reverse }));
  await page.goto("./?route=LGA-LIT");
  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Only the other direction has covered one-stop itineraries");
  const open = alert.getByRole("button", { name: "Open LIT to LGA" });
  await open.focus();
  expect((await focused(page))?.outline).toBe(3);
  await page.keyboard.press("Tab");
  await expect(alert.getByRole("button", { name: "Back to the example" })).toBeFocused();
  expect((await focused(page))?.outline).toBe(3);
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("region", { name: /Itineraries, by departure time/ })).toBeVisible();
  await expect(page.getByLabel("Route")).toHaveValue("LIT-LGA");
});

test("a route from the API is selected by keyboard alone (specs/006 US1)", async ({ page }) => {
  const route = apiFixture("routes/LIT-BOS.json") as ApiRoute;
  await stubApi(page, () => ({ status: 200, body: route }));
  await page.goto("./?route=LIT-BOS");
  const list = page.getByRole("region", { name: /Itineraries, by departure time/ });
  const first = list.getByRole("button").first();
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(first).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("article")).toBeVisible();
});

test("search works by keyboard alone (specs/007 FR-016)", async ({ page }) => {
  const litBos = apiFixture("routes/LIT-BOS.json") as ApiRoute;
  await stubSearch(page);
  await stubApi(page, (id) => (id === "LIT-BOS" ? { status: 200, body: litBos } : "hang"));
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("./");
  const find = page.getByRole("region", { name: "Find a trip" });
  // Tabs: arrow keys move between them.
  await find.getByRole("tab", { name: "By airports" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(find.getByRole("tab", { name: "By flight numbers" })).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(find.getByRole("tab", { name: "By airports" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  // Combobox: type, arrow to an option, Enter.
  await page.keyboard.press("Tab");
  await page.keyboard.type("lit");
  await expect(
    page.getByRole("listbox", { name: "From suggestions" }).getByRole("option").first(),
  ).toBeVisible();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("Enter");
  await expect(find.getByRole("combobox", { name: "From" })).toHaveValue("Little Rock (LIT)");
  await page.keyboard.press("Tab");
  await page.keyboard.type("bos");
  await expect(
    page.getByRole("listbox", { name: "To suggestions" }).getByRole("option").first(),
  ).toBeVisible();
  await page.keyboard.press("Enter");
  const results = find.getByRole("region", { name: /to Boston/ });
  await expect(results).toBeVisible();
  // The first result opens in the explorer with Enter.
  await results.getByRole("button").first().focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#route-heading")).toHaveText("Little Rock (LIT) to Boston (BOS)");
  // The paste box: type and submit with the keyboard.
  await find.getByRole("tab", { name: "By airports" }).focus();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Tab");
  await page.keyboard.type("DL1565 DL557");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(find.getByText("Read: DL 1565, DL 557")).toBeVisible();
});

test("coverage fallbacks work by keyboard alone (specs/008 FR-013)", async ({ page }) => {
  const litLga = apiFixture("routes/LIT-LGA.json") as ApiRoute;
  await stubSearch(page);
  await stubApi(page, (id) => (id === "LIT-LGA" ? { status: 200, body: litLga } : "hang"));
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("./check/?flights=DL7001,DL7002");
  const find = page.getByRole("region", { name: "Find a trip" });
  await expect(find.getByText(/These flights do not meet/)).toBeVisible();
  // An alternative opens in the explorer with Enter, with a visible outline.
  const alternative = find.getByRole("button", { name: /LIT to LGA/ }).first();
  await alternative.focus();
  expect(
    await alternative.evaluate((el) => parseFloat(getComputedStyle(el).outlineWidth)),
  ).toBeGreaterThanOrEqual(3);
  await page.keyboard.press("Enter");
  await expect(page.locator("#route-heading")).toHaveText(/Little Rock \(LIT\) to New York/);
  // The "All 13" link is reachable by Tab from the last alternative.
  await page.goto("./check/?flights=DL7001,DL7002");
  await find
    .getByRole("button", { name: /LIT to LGA/ })
    .last()
    .focus();
  await page.keyboard.press("Tab");
  await expect(find.getByRole("link", { name: /All 13 covered itineraries/ })).toBeFocused();
});

test("the covered other direction is reached by Tab and opened with Enter (specs/008 US4)", async ({
  page,
}) => {
  await stubSearch(page);
  const { link } = await browseUncoveredPair(page);
  await page.keyboard.press("Tab");
  await expect(link).toBeFocused();
  expect((await focused(page))?.outline).toBeGreaterThanOrEqual(3);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\?route=LIT-LGA$/);
});

test("the install button works by keyboard, with a 3 px outline (specs/009 FR-018)", async ({
  page,
}) => {
  await openOfflineWithInstall(page, 360);
  await page.getByRole("link", { name: "Source code" }).focus();
  await page.keyboard.press("Tab");
  const button = page.getByRole("button", { name: "Install the app" });
  await expect(button).toBeFocused();
  expect((await focused(page))?.outline).toBe(3);
  await page.keyboard.press("Enter");
  await expect(button).toHaveCount(0);
});

test("a two-stop trip's details and its connections work by keyboard (specs/010 FR-015)", async ({
  page,
}) => {
  await stubSearch(page);
  await page.goto("./check/?flights=DL8201,DL8202,DL8203");
  const find = page.getByRole("region", { name: "Find a trip" });
  await expect(find.getByText(/the whole trip worked on 98%/)).toBeVisible();
  // From "Find", the first stop is the trip's details.
  await find.getByRole("button", { name: "Find" }).focus();
  await page.keyboard.press("Tab");
  expect((await focused(page))?.outline).toBeGreaterThanOrEqual(3);
  await page.keyboard.press("Enter");
  await expect(find.getByText(/the connection at ATL .* failed on 3 days/)).toBeVisible();
  // Without a covered trip, each connection is a button.
  await page.goto("./check/?flights=DL8201,DL8212,DL8203");
  await expect(find.getByText(/together they are not a covered trip/)).toBeVisible();
  await find.getByRole("button", { name: "Find" }).focus();
  await page.keyboard.press("Tab");
  await expect(find.getByRole("button", { name: "DL 8201 and DL 8212" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(find.getByRole("button", { name: "DL 8212 and DL 8203" })).toBeFocused();
});
