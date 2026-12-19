import { expect, test } from "@playwright/test";
import { agent } from "./agent";
import { signIn } from "./signIn";

test.describe("a visitor who isn't signed in", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("sees only the sign-in page", async ({ page }) => {
    for (const path of ["", "scoreboard", "claims/CLM-1001"]) {
      await page.goto(`/#/${path}`);
      await expect(page.getByRole("heading")).toHaveText("Sign in");
      await expect(page.getByRole("link")).toHaveCount(0);
    }
  });

  test("needs the right password", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Email address").fill("dana@undercover.example");
    await page.getByLabel("Password").fill("a guess");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toContainText("don't match");
  });

  test("goes on to the page they asked for, and can sign out", async ({
    page,
    request,
  }) => {
    const work = agent(request, "CLM-1019");
    await work.start();
    await work.approve(3000);

    await page.goto("/#/claims/CLM-1019");
    await signIn(page, "Marcus Oyelaran");
    const decision = page.getByRole("region", { name: "Decision" });
    await expect(decision).toContainText("Approved for $3,000.00");
    await expect(decision).toContainText("You can't sign off payouts over");
    await expect(decision.getByRole("button")).toHaveCount(0);

    await page.reload();
    await expect(page.getByRole("banner")).toContainText("Marcus Oyelaran");
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading")).toHaveText("Sign in");
  });
});
