import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

/** Play the agent's part on one claim, through the API it uses. */
function agent(request: APIRequestContext, claimId: string) {
  const post = (action: string, data: object) =>
    request.post(`/api/claims/${claimId}/${action}`, { data });
  return {
    start: () => post("start", { thread_id: "end-to-end" }),
    step: (title: string) => post("steps", { title, detail: "" }),
    approve: (payout: number) =>
      post("decision", {
        reason: "The wording covers this and the documents support it.",
        policy_section: "10. How we work out your payment",
        decision: "approve",
        payout,
      }),
    pay: (amount: number) => post("payment", { amount }),
  };
}

function queueRow(page: Page, claimId: string) {
  return page
    .getByRole("row")
    .filter({ has: page.getByRole("link", { name: claimId }) });
}

test("a small claim goes straight through", async ({ page, request }) => {
  const work = agent(request, "CLM-1001");
  await page.goto("/");
  await expect(queueRow(page, "CLM-1001")).toContainText("Waiting");

  await work.start();
  await expect(queueRow(page, "CLM-1001")).toContainText("In progress");
  await page.getByRole("link", { name: "CLM-1001" }).click();
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision).toContainText("The agent is working on this claim");

  await work.step("Read the claim");
  await expect(page.getByRole("listitem")).toContainText("Read the claim");

  await work.approve(420);
  await expect(decision).toContainText("Approved for $420.00");
  await expect(decision).toContainText("Not paid yet");
  await expect(decision.getByRole("button")).toHaveCount(0);

  await work.pay(420);
  await expect(decision).toContainText("Paid $420.00");
  await page.getByRole("link", { name: "Queue" }).click();
  await expect(queueRow(page, "CLM-1001")).toContainText("Decided");
});

test("a large claim waits for a handler", async ({ page, request }) => {
  const work = agent(request, "CLM-1008");
  await work.start();
  await work.approve(2240);
  const payment = await work.pay(2240);
  expect(payment.status()).toBe(409);
  expect(await payment.text()).toContain("Payment blocked");

  await page.goto("/#/claims/CLM-1008");
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision).toContainText("Approved for $2,240.00");
  await expect(decision).not.toContainText("Paid $");

  await decision.getByLabel("Your name").selectOption("Dana Whitfield");
  await decision
    .getByRole("button", { name: "Sign off and pay $2,240.00" })
    .click();
  await expect(decision).toContainText("Paid $2,240.00");
  await expect(decision).toContainText("Dana Whitfield");
  await expect(decision.getByRole("button")).toHaveCount(0);

  const again = await work.pay(2240);
  expect(again.status()).toBe(409);
});
