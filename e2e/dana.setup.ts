import { expect, test as setup } from "@playwright/test";
import { DANA_SIGNED_IN, signIn } from "./signIn";

setup("Dana Whitfield signs in", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "Dana Whitfield");
  await expect(page.getByRole("navigation")).toBeVisible();
  await page.context().storageState({ path: DANA_SIGNED_IN });
});
