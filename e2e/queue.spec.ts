import { expect, test } from "@playwright/test";

test("the dashboard shows the queue", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("rowheader", { name: /^CLM-/ })).toHaveCount(25);
});

test("the dashboard shows the agent's instructions", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  for (const name of ["The to-do list", "How to decide"])
    await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(
    page.getByRole("listitem").filter({ hasText: "Wild animals" }),
  ).toBeVisible();
});
