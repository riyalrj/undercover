import { expect, test } from "@playwright/test";

test("the Configuration page shows what the claim agent is told", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Configuration" }).click();
  await expect(page.getByRole("row", { name: /Version 1/ })).toContainText(
    "Current",
  );
  await expect(
    page.getByRole("heading", { name: "How to decide" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Version 1", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Version 1");
});

test("a setting and the look are still there after a reload", async ({
  page,
}) => {
  await page.goto("/#/settings");
  const limit = page.getByLabel("Spending limit for each round");
  await limit.fill("0.75");
  const save = page.getByRole("button", { name: "Save changes" });
  await save.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("$0.50 to $0.75");
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(save).toBeFocused();

  await save.click();
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Last changed by Dana Whitfield")).toBeVisible();

  const background = () =>
    page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const light = await background();
  await page.getByLabel("Dark").check();
  await expect.poll(background).not.toBe(light);
  const dark = await background();

  await page.reload();
  await expect(limit).toHaveValue("0.75");
  await expect(page.getByLabel("Dark")).toBeChecked();
  expect(await background()).toBe(dark);
});
