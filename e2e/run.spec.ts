import { expect, test } from "@playwright/test";
import { agent } from "./agent";

test("the queue page follows a dispatch", async ({ page, request }) => {
  await page.goto("/");
  const panel = page.getByRole("region", { name: "The latest dispatch" });
  await expect(panel).toContainText("There hasn't been a dispatch yet");

  const settings = { agents: 2, model: "stand-in", reasoning_effort: "none" };
  const started = await request.post("/api/runs/dispatches", {
    data: settings,
  });
  const { run_id } = (await started.json()) as { run_id: number };
  await expect(panel).toContainText("The agent is working the queue");

  const claim = panel.getByRole("listitem").filter({ hasText: "CLM-1011" });
  await expect(claim).toContainText("Waiting");
  const work = agent(request, "CLM-1011");
  await work.start();
  await expect(claim).toContainText("In progress");
  await work.approve(100);
  await work.pay(100);
  await expect(claim).toContainText("Decided");

  await request.post(`/api/runs/${String(run_id)}/finish`);
  await expect(panel.getByRole("heading")).toHaveText("The latest dispatch");
});
