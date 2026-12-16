// The deployed page shows the landing figures (FR-025). Expected texts are the hand-checked
// ones of landing-expected.ts, not computed with the code under test.
import { expect, test } from "@playwright/test";
import { EXPECTED } from "../fixtures/landing-expected";

test("the live site shows the landing comparison", async ({ page }) => {
  await page.goto("./");
  await expect(page).toHaveTitle("Travel Check");
  await expect(page.locator("#route-heading")).toHaveText(EXPECTED.heading, {
    timeout: 30_000,
  });
  const example = page.getByRole("region", { name: /^The example:/ });
  await expect(example).toContainText(EXPECTED.comparison);
  const cards = example.getByRole("article");
  for (const text of EXPECTED.a) await expect(cards.nth(0)).toContainText(text);
  for (const text of EXPECTED.b) await expect(cards.nth(1)).toContainText(text);
  for (const text of EXPECTED.difference)
    await expect(example.locator(".difference")).toContainText(text);
});

// The /check address on GitHub Pages (specs/007-route-search research R7): the copied shell
// loads with or without the trailing slash, and the query survives the redirect.
for (const path of ["./check?flights=DL988,DL1497", "./check/?flights=DL988,DL1497"]) {
  test(`the live site opens a lookup link: ${path}`, async ({ page }) => {
    await page.goto(path);
    const find = page.getByRole("region", { name: "Find a trip" });
    await expect(find.getByText("Read: DL 988, DL 1497")).toBeVisible({ timeout: 30_000 });
  });
}
