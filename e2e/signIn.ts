import { expect, type Page } from "@playwright/test";

/** Where the browser keeps Dana Whitfield's sign-in, which every test starts with. */
export const DANA_SIGNED_IN = "e2e/.auth/dana.json";

/** Sign a handler in on the sign-in page. */
export async function signIn(page: Page, name: string) {
  const email = `${name.toLowerCase().replace(" ", ".")}@undercover.example`;
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill("end-to-end");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("banner")).toContainText(name);
}
