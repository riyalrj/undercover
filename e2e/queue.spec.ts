import { expect, test } from "@playwright/test";

test("the dashboard shows the queue", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("rowheader", { name: /^CLM-/ })).toHaveCount(25);
});

test("the dashboard shows the agent's instructions", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "How to decide" }),
  ).toBeVisible();
  await expect(
    page.getByRole("row", { name: "Per-item limit $150 $300 $500" }),
  ).toBeVisible();
});
