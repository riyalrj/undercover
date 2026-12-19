import { expect, test } from "@playwright/test";
import { agent, asked } from "./agent";

test("a dispatch from the start to its summary", async ({ page, request }) => {
  await page.goto("/");
  const panel = page.getByRole("region", { name: "The latest dispatch" });
  await expect(panel).toContainText("There hasn't been a dispatch yet");

  await panel.getByLabel("Claim agents at once").fill("5");
  await panel.getByRole("button", { name: "Start a dispatch" }).click();
  await expect(panel.getByRole("button")).toHaveText("Starting");
  await expect.poll(() => asked(request)).toContain('/dispatches {"agents":5}');

  const settings = { agents: 5, model: "stand-in", reasoning_effort: "none" };
  const started = await request.post("/api/runs/dispatches", {
    data: settings,
  });
  const { run_id } = (await started.json()) as { run_id: number };
  await expect(panel).toContainText("The agent is working the queue");
  await expect(panel.getByRole("button")).toHaveText("Start a dispatch");

  const row = (claimId: string) =>
    panel.getByRole("listitem").filter({ hasText: claimId });
  await expect(row("CLM-1011")).toContainText("Waiting");
  const small = agent(request, "CLM-1011");
  await small.start();
  await expect(row("CLM-1011")).toContainText("In progress");
  await small.spend(run_id, 0.0123);
  await expect(panel).toContainText("$0.0123");
  await small.approve(100);
  await small.pay(100);
  await expect(row("CLM-1011")).toContainText("Decided");

  const large = agent(request, "CLM-1012");
  await large.start();
  await large.approve(1250);
  await agent(request, "CLM-1013").start();

  await request.post(`/api/runs/${String(run_id)}/finish`);
  await expect(panel.getByRole("heading")).toHaveText("The latest dispatch");
  const left = panel.getByLabel("Still to do");
  await expect(left).toContainText("CLM-1012 $1,250.00");
  await expect(left.getByRole("link", { name: "CLM-1013" })).toBeVisible();
});
