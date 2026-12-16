// The offline notice and the install button (specs/009-installable-app contracts/ui.md).
import { expect, openOfflineWithInstall, test } from "../browser";

test("the offline notice and the install button at 360 px", async ({ page }) => {
  await openOfflineWithInstall(page, 360);
  await expect(page.getByRole("banner")).toHaveScreenshot("offline-notice-360.png");
  await expect(page.getByRole("contentinfo")).toHaveScreenshot("install-button-360.png");
});
