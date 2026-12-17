// The published data in the production build, whatever trips it holds (specs/011 D53). The
// other browser tests use the tests' fixed examples; this one runs on the build that goes live.
import type { RouteFile, ShowcaseIndex } from "@contract";
import { publishedFiles, publishedLanding } from "../fixtures/published";
import { expect, landing, openLanding, test } from "../browser";

const files = publishedFiles();
const index = files["index.json"] as ShowcaseIndex;

test("the landing comparison shows the published figures", async ({ page }) => {
  const expected = publishedLanding();
  await openLanding(page, 360);
  await expect(page.locator("#route-heading")).toHaveText(expected.heading);
  const cards = landing(page).getByRole("article");
  await expect(cards).toHaveCount(2);
  for (const [k, texts] of expected.cards.entries())
    for (const text of texts) await expect(cards.nth(k)).toContainText(text);
  await expect(page.getByRole("contentinfo")).toContainText(`Data period ${expected.period}.`);
});

for (const { route_id } of index.routes) {
  test(`${route_id} opens with its figures`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const [first] = (files[`routes/${route_id}.json`] as RouteFile).itineraries;
    if (!first) throw new Error(`${route_id} has no itineraries`);
    await page.setViewportSize({ width: 360, height: 900 });
    const id = encodeURIComponent(first.itinerary_id);
    await page.goto(`./?route=${route_id}&itinerary=${id}`);
    await expect(page.getByLabel("Route")).toHaveValue(route_id);
    const { count_feasible: ok, paired_days: days } = first.result;
    await expect(page.getByRole("main")).toContainText(
      `${String(Math.round((100 * ok) / days))}% of ${String(days)} days`,
    );
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
    expect(errors).toEqual([]);
  });
}
