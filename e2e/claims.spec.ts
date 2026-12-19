import { createServer } from "node:http";
import { expect, test } from "@playwright/test";
import { agent, queueRow } from "./agent";

/** A stand-in for the agent's service, which notes what the backend asks of it. */
const asked: string[] = [];
const service = createServer((request, response) => {
  asked.push(`${request.method ?? ""} ${request.url ?? ""}`);
  response.writeHead(202).end();
});

test.beforeAll(() => {
  service.listen(8003, "127.0.0.1");
});

test.afterAll(() => {
  service.close();
});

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
  await decision.getByRole("button", { name: "Sign off $2,240.00" }).click();
  await expect(decision).toContainText("Dana Whitfield");
  await expect(decision).toContainText("Not paid yet. The agent pays it next.");
  await expect(page.locator(".status")).toHaveText("In progress");
  await expect(decision.getByRole("button")).toHaveCount(0);
  await expect.poll(() => asked).toEqual(["POST /claims/CLM-1008/resume"]);

  await work.pay(2240);
  await expect(decision).toContainText("Paid $2,240.00");
  await expect(page.locator(".status")).toHaveText("Decided");

  const another = await work.pay(900);
  expect(another.status()).toBe(409);
});

test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  const work = agent(request, "CLM-1010");
  await work.start();
  await work.fail("TimeoutError: no reply");
  await page.goto("/");
  await expect(queueRow(page, "CLM-1010")).toContainText("Waiting");

  await work.start();
  await expect(queueRow(page, "CLM-1010")).toContainText("In progress");
  await work.fail("It finished without a decision.");
  await expect(queueRow(page, "CLM-1010")).toContainText("Left for a handler");

  await page.getByRole("link", { name: "CLM-1010" }).click();
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision).toContainText("Left for a handler");
  await expect(decision).toContainText("It finished without a decision.");
  await expect(page.getByRole("listitem")).toHaveText([
    /^Couldn't finish, so back in the queue/,
    /^Trying again/,
    /^Couldn't finish, so left for a handler/,
  ]);
});
