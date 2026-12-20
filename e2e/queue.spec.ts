import { expect, test } from "@playwright/test";

test("the dashboard shows the queue", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("rowheader", { name: /^CLM-/ })).toHaveCount(25);
});
