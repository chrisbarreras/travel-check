// "Find a trip" in a real browser (specs/007-route-search US1 to US4). The data service is a
// stand-in that answers with responses the API itself wrote (tests/fixtures/api/); nothing
// leaves the machine.
import type { ApiRoute } from "@contract";
import {
  browseTwoStopPair,
  browseUncoveredPair,
  expect,
  stubApi,
  stubSearch,
  test,
} from "../browser";
import { apiFixture } from "../fixtures/committed";

const LIT_BOS = apiFixture("routes/LIT-BOS.json") as ApiRoute;

const findTrip = (page: import("@playwright/test").Page) =>
  page.getByRole("region", { name: "Find a trip" });

test.describe("browse by airports (US1)", () => {
  test("from typing to an itinerary in the explorer (SC-001)", async ({ page }) => {
    await stubSearch(page);
    await stubApi(page, (id) => (id === "LIT-BOS" ? { status: 200, body: LIT_BOS } : "hang"));
    await page.goto("./");
    const from = findTrip(page).getByRole("combobox", { name: "From" });
    await from.click();
    await from.fill("Lit");
    await expect(
      page.getByRole("listbox", { name: "From suggestions" }).getByRole("option").first(),
    ).toBeVisible();
    await page.keyboard.press("Enter");
    const to = findTrip(page).getByRole("combobox", { name: "To" });
    await to.fill("Bos");
    await expect(
      page.getByRole("listbox", { name: "To suggestions" }).getByRole("option").first(),
    ).toBeVisible();
    await page.keyboard.press("Enter");
    const results = findTrip(page).getByRole("region", { name: /Little Rock \(LIT\) to Boston/ });
    await expect(results.getByRole("listitem")).toHaveCount(LIT_BOS.route.itineraries.length);
    await results.getByRole("button").first().click();
    await expect(page.locator("#route-heading")).toHaveText("Little Rock (LIT) to Boston (BOS)");
    expect(new URL(page.url()).searchParams.get("route")).toBe("LIT-BOS");
    expect(new URL(page.url()).searchParams.get("itinerary")).not.toBeNull();
  });
});

test.describe("paste flight numbers (US2)", () => {
  test("finds the itinerary and updates the address to its link", async ({ page }) => {
    await stubSearch(page);
    await page.goto("./");
    await findTrip(page).getByRole("tab", { name: "By flight numbers" }).click();
    await findTrip(page)
      .getByLabel(/Flight numbers, or text/)
      .fill("DELTA 1565 DEPART LIT 6:00AM\nDELTA 557 DEPART ATL 9:30AM");
    await findTrip(page).getByRole("button", { name: "Find" }).click();
    await expect(findTrip(page).getByText("Read: DL 1565, DL 557")).toBeVisible();
    await expect(
      findTrip(page)
        .getByRole("button", { name: /LIT to LGA/ })
        .first(),
    ).toBeVisible();
    expect(new URL(page.url()).pathname).toMatch(/\/check\/$/);
    expect(new URL(page.url()).search).toBe("?flights=DL1565,DL557");
  });

  test("never shows a rate for a number not in the data (SC-003)", async ({ page }) => {
    await stubSearch(page);
    await page.goto("./");
    await findTrip(page).getByRole("tab", { name: "By flight numbers" }).click();
    await findTrip(page)
      .getByLabel(/Flight numbers, or text/)
      .fill("AF 3584 DL 557");
    await findTrip(page).getByRole("button", { name: "Find" }).click();
    await expect(findTrip(page).getByText(/AF 3584 is not in the U.S. on-time data/)).toBeVisible();
    await expect(findTrip(page)).not.toContainText(/worked on/);
  });
});

test.describe("the /check link (US3)", () => {
  for (const path of [
    "./check/?flights=DL1565,DL557&date=2026-03-14",
    "./check?flights=DL1565,DL557&date=2026-03-14",
  ]) {
    test(`runs the lookup from ${path}`, async ({ page }) => {
      await stubSearch(page);
      await page.goto(path);
      await expect(
        findTrip(page)
          .getByText(/History for March 2025:/)
          .first(),
      ).toBeVisible();
    });
  }

  test("an unreadable link shows the search, not an error page", async ({ page }) => {
    await stubSearch(page);
    await page.goto("./check/?flights=hello");
    await expect(findTrip(page).getByText(/"hello" is not a flight number/)).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Travel Check");
  });
});

test.describe("while the data service sleeps (US4)", () => {
  test("says it is waking, then searches the example routes (SC-007)", async ({ page }) => {
    await page.clock.install();
    await stubSearch(page, { lookup: () => "hang" });
    await page.goto("./");
    await findTrip(page).getByRole("tab", { name: "By flight numbers" }).click();
    const files = (await (
      await page.request.get("./data/showcase/routes/LIT-LGA.json")
    ).json()) as {
      itineraries: { find: { legs: { flight_number: string }[] } }[];
    };
    const legs = files.itineraries[0]?.find.legs.map((l) => l.flight_number).join(" ") ?? "";
    await findTrip(page)
      .getByLabel(/Flight numbers, or text/)
      .fill(legs);
    await findTrip(page).getByRole("button", { name: "Find" }).click();
    await page.clock.runFor(1_500);
    await expect(findTrip(page).getByText(/Waking the data service/)).toBeVisible();
    await page.clock.runFor(95_000);
    await expect(findTrip(page).getByText(/Search is unavailable right now/)).toBeVisible();
    await expect(findTrip(page).getByText("Example routes (always available)")).toBeVisible();
    // FR-014: Retry asks the service again.
    const asked = page.waitForRequest((r) => r.url().includes("/v1/lookup"));
    await findTrip(page).getByRole("button", { name: "Retry" }).click();
    await asked;
  });
});

test.describe("coverage fallbacks (specs/008)", () => {
  test("two flights not covered together: the reason, the hub figure and the records", async ({
    page,
  }) => {
    await stubSearch(page);
    await page.goto("./check/?flights=DL7031,DL7032");
    const find = findTrip(page);
    await expect(find.getByText(/not a covered one-stop itinerary/)).toBeVisible();
    await expect(find.getByText(/Similar connections at ATL, not these flights/)).toBeVisible();
    await expect(find.getByRole("region", { name: "DL 7031: its own record" })).toBeVisible();
    await expect(find.getByText(/Covered itineraries from LIT to BOS/)).toBeVisible();
  });
});

test("each fact of a flight record is on its own line (specs/008 review round 3)", async ({
  page,
}) => {
  await stubSearch(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("./check/?flights=DL7071");
  const record = findTrip(page).getByRole("region", { name: "DL 7071: its own record" });
  await expect(record).toBeVisible();
  const boxes = await record
    .locator("li")
    .first()
    .locator("span")
    .evaluateAll((els) =>
      els.map((el) => el.getBoundingClientRect()).map((b) => [b.top, b.bottom]),
    );
  expect(boxes.length).toBe(4);
  for (let k = 1; k < boxes.length; k++) {
    expect(boxes[k]?.[0]).toBeGreaterThanOrEqual(boxes[k - 1]?.[1] ?? Infinity);
  }
});

test("the covered other direction opens with a click (specs/008 US4)", async ({ page }) => {
  await stubSearch(page);
  const { find, link } = await browseUncoveredPair(page);
  await link.click();
  await expect(page).toHaveURL(/\?route=LIT-LGA$/);
  await expect(page.locator("#route-heading")).toHaveText(/Little Rock \(LIT\) to New York/);
  await expect(find).toBeVisible();
});

test("the message about an uncovered pair stays when the field loses focus", async ({ page }) => {
  await stubSearch(page);
  const { find } = await browseUncoveredPair(page);
  await page.getByRole("heading", { level: 1 }).click();
  await expect(find.getByText(/No one-stop itinerary from/)).toBeVisible();
  await expect(find.getByText(/connect at/).first()).toBeVisible();
});

test.describe("trips with two stops (specs/010)", () => {
  test("three pasted flights: the whole trip's result, then its connections (US1)", async ({
    page,
  }) => {
    await stubSearch(page);
    await page.goto("./");
    const find = findTrip(page);
    await find.getByRole("tab", { name: "By flight numbers" }).click();
    await find.getByLabel(/Flight numbers, or text/).fill("DL 8201, DL 8202, DL 8203");
    await find.getByRole("button", { name: "Find" }).click();
    await expect(
      find.getByText("the whole trip worked on 98% of 363 days, Jul 2024 – Jun 2025"),
    ).toBeVisible();
    expect(new URL(page.url()).search).toBe("?flights=DL8201,DL8202,DL8203");
    const part = find.getByText(/the connection at SEA .* failed on 3 more days/);
    await expect(part).toBeHidden();
    await find.getByText("Connections and months").click();
    await expect(part).toBeVisible();
    await expect(find.getByRole("table", { name: "The whole trip, by month" })).toBeVisible();
  });

  test("a link with three flights that form no trip offers each connection", async ({ page }) => {
    await stubSearch(page, {
      lookup: () => ({ status: 200, body: apiFixture("lookup/DL7001,DL7002.json") }),
    });
    await page.goto("./check/?flights=DL8201,DL8212,DL8203");
    const find = findTrip(page);
    await expect(find.getByText(/together they are not a covered trip/)).toBeVisible();
    await expect(find).not.toContainText(/worked on/);
    await find.getByRole("button", { name: "DL 8201 and DL 8212" }).click();
    await expect(page).toHaveURL(/\?flights=DL8201,DL8212$/);
  });

  test("a pair that only two-stop trips serve (US2)", async ({ page }) => {
    await stubSearch(page);
    await stubApi(page, () => ({
      status: 404,
      body: apiFixture("errors/not-covered-SEA-MIA.json"),
    }));
    const { find, trips } = await browseTwoStopPair(page);
    await expect(find.getByText(/No one-stop itinerary from Little Rock/)).toBeVisible();
    await expect(trips.getByText(/the whole trip worked on 98%/)).toBeVisible();
  });

  test("the card does not overflow at 320 px, open or closed", async ({ page }) => {
    await stubSearch(page);
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto("./check/?flights=DL8201,DL8202,DL8203&date=2026-03-14");
    const find = findTrip(page);
    await expect(
      find.getByText("History for March 2025: worked on 100% of 31 days."),
    ).toBeVisible();
    await find.getByText("Connections and months").click();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBe(0);
  });
});
