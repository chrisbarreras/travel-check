// Routes from the API in a real browser (specs/006 US1, US3). The API is a stand-in that
// answers with responses the API itself wrote (tests/fixtures/api/); nothing leaves the
// machine, and Playwright's clock drives the waking timeouts.
import type { ApiRoute } from "@contract";
import { expect, stubApi, test, TEST_API } from "../browser";
import { apiFixture, committedManifest } from "../fixtures/committed";

const LIT_BOS = apiFixture("routes/LIT-BOS.json") as ApiRoute;
const REVERSE = apiFixture("errors/reverse-LGA-LIT.json");
const NOT_COVERED = apiFixture("errors/not-covered-SEA-MIA.json");

/** Resolves when the page next asks the stand-in API (register before triggering it). */
const nextApiRequest = (page: import("@playwright/test").Page) =>
  page.waitForRequest((r) => r.url().startsWith(TEST_API));

const list = (page: import("@playwright/test").Page) =>
  page.getByRole("region", { name: /Itineraries, by departure time/ });

test.describe("a route from the API (US1)", () => {
  test("shows every itinerary, with the figures the service sent", async ({ page }) => {
    await stubApi(page, (id) => (id === "LIT-BOS" ? { status: 200, body: LIT_BOS } : "hang"));
    await page.goto("./?route=LIT-BOS");
    await expect(
      page.getByRole("heading", { name: "Little Rock (LIT) to Boston (BOS)" }),
    ).toBeVisible();
    const cards = list(page).locator("[data-itinerary]");
    await expect(cards).toHaveCount(LIT_BOS.route.itineraries.length);
    for (const it of LIT_BOS.route.itineraries) {
      const card = list(page).locator(`[data-itinerary="${it.itinerary_id}"]`);
      if (it.result.status === "ok" && it.result.rate !== null) {
        const pct = `${String(Math.round(it.result.rate * 100))}%`;
        await expect(card).toContainText(pct);
        await expect(card).toContainText(`${String(it.result.paired_days)} days`);
      } else {
        await expect(card).toContainText(/insufficient data/i);
        await expect(card).not.toContainText(/\d+%/);
      }
    }
    const ok = LIT_BOS.route.itineraries.find((i) => i.result.status === "ok");
    if (!ok) throw new Error("fixture has a rated itinerary");
    await list(page).locator(`[data-itinerary="${ok.itinerary_id}"]`).click();
    await expect(page.getByRole("slider")).toBeVisible();
    expect(new URL(page.url()).searchParams.get("route")).toBe("LIT-BOS");
  });

  test("names the covered direction and the data period", async ({ page }) => {
    await stubApi(page, (id) =>
      id === "LGA-LIT" ? { status: 404, body: REVERSE } : { status: 404, body: NOT_COVERED },
    );
    await page.goto("./?route=LGA-LIT");
    await expect(page.getByRole("alert")).toContainText(
      "Only the other direction has covered one-stop itineraries",
    );
    await page.goto("./?route=SEA-MIA");
    await expect(page.getByRole("alert")).toContainText("July 2024 to June 2025");
  });

  test("a showcase route shows from its file at once, then gains the full list (FR-004, FR-016)", async ({
    page,
  }) => {
    const full = apiFixture("routes/LIT-LGA.json") as ApiRoute;
    let answer = false;
    await stubApi(page, (id) =>
      answer && id === "LIT-LGA" ? { status: 200, body: full } : "hang",
    );
    await page.goto("./?route=MCO-LAS");
    await expect(list(page).locator("[data-itinerary]")).toHaveCount(12);
    await expect(page.getByText("Waking the data service")).toHaveCount(0);
    answer = true;
    // An itinerary only the API's list has opens by its address (SC-001, review round 2).
    const extra = full.route.itineraries.find((i) => i.itinerary_id.includes("SYNTHETIC-EXTRA"));
    if (!extra) throw new Error("fixture has the extra itinerary");
    await page.goto(`./?route=LIT-LGA&itinerary=${encodeURIComponent(extra.itinerary_id)}`);
    await expect(list(page).locator("[data-itinerary]")).toHaveCount(full.route.itineraries.length);
    await expect(page.getByRole("article")).toBeVisible();
    await expect(page.getByText("linked example was not found")).toHaveCount(0);
  });
});

test.describe("while the data service sleeps or fails (US3)", () => {
  test("waking, then the route without a reload", async ({ page }) => {
    await page.clock.install();
    let calls = 0;
    await stubApi(page, () => {
      calls += 1;
      return calls < 3 ? "hang" : { status: 200, body: LIT_BOS };
    });
    let asked = nextApiRequest(page);
    await page.goto("./?route=LIT-BOS");
    await asked;
    await page.clock.fastForward(1_000); // a second of silence (SC-005)
    const waking = page.getByRole("status").filter({ hasText: "Waking the data service" });
    await expect(waking).toBeVisible();
    await page.clock.fastForward(7_000); // the first attempt times out
    await expect(page.locator("main")).not.toContainText(/worked on \d+%/);
    asked = nextApiRequest(page);
    await page.clock.fastForward(5_000);
    await asked;
    await page.clock.fastForward(8_000);
    asked = nextApiRequest(page);
    await page.clock.fastForward(5_000);
    await asked; // the third attempt is answered
    await expect(list(page)).toBeVisible();
    await expect(waking).toHaveCount(0);
  });

  test("unavailable after the time limit, and Retry", async ({ page }) => {
    await page.clock.install();
    let ready = false;
    await stubApi(page, () => (ready ? { status: 200, body: LIT_BOS } : "hang"));
    let asked = nextApiRequest(page);
    await page.goto("./?route=LIT-BOS");
    // Attempts at 0, 13, 26, ... 78 s; the seventh times out at 86 s, past the 90 s limit
    // once the next pause is counted.
    for (let attempt = 1; attempt <= 7; attempt += 1) {
      await asked;
      await page.clock.fastForward(8_000);
      if (attempt < 7) {
        asked = nextApiRequest(page);
        await page.clock.fastForward(5_000);
      }
    }
    const alert = page.getByRole("alert");
    await expect(alert).toContainText("This route is unavailable right now");
    await expect(alert).not.toContainText(/\d+%/);
    ready = true;
    await alert.getByRole("button", { name: "Retry" }).click();
    await expect(list(page)).toBeVisible();
  });

  test("errors and another data version show unavailable, never a number", async ({ page }) => {
    const version = committedManifest();
    const other: ApiRoute = {
      ...LIT_BOS,
      data_version: { ...LIT_BOS.data_version, config_sha256: "f".repeat(64) },
    };
    expect(version.config_sha256).not.toBe(other.data_version.config_sha256);
    await stubApi(page, (id) =>
      id === "LIT-BOS"
        ? { status: 200, body: other }
        : {
            status: 429,
            body: { error: "too_many_requests", message: "Slow down.", retry_after_s: 30 },
          },
    );
    await page.goto("./?route=LIT-BOS");
    await expect(page.getByRole("alert")).toContainText("unavailable right now");
    await page.goto("./?route=LIT-ATL");
    await expect(page.getByRole("alert")).toContainText("unavailable right now");
    await expect(page.locator("main")).not.toContainText(/worked on \d+%/);
  });
});
