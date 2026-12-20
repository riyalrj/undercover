import { expect, test } from "@playwright/test";
import { agent, asked } from "./agent";

test("an evaluation from the start to its scores", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Scoreboard" }).click();
  await expect(page.getByRole("heading", { level: 2 })).toHaveText(
    "There hasn't been an evaluation yet",
  );

  await page.getByLabel("Claims").selectOption("Held-out set, tiny claims");
  await page.getByLabel("Claim agents at once").fill("5");
  await page.getByRole("button", { name: "Start an evaluation" }).click();
  await expect
    .poll(() => asked(request))
    .toContain('/evaluations {"agents":5,"claim_set":"held_out","tiny":true}');

  const started = await request.post("/api/runs/evaluations", {
    data: { agents: 5, claim_set: "held_out", tiny: true },
  });
  const { run_id } = (await started.json()) as { run_id: number };
  const run = `/api/runs/${String(run_id)}`;
  const row = page.getByRole("row").filter({ hasText: "Version 1" });
  await expect(row).toContainText("0 of 5 claims");

  const listed = await request.get(`${run}/claims`);
  const copies = (await listed.json()) as { claim_id: string }[];
  for (const { claim_id } of copies) {
    const work = agent(request, claim_id);
    await work.start();
    await work.spend(run_id, 0.002);
    await work.approve(1250);
  }
  await expect(row).toContainText("5 of 5 claims");
  await request.post(`${run}/finish`);
  await expect(row.getByRole("cell")).toHaveCount(8);
  await expect(row).toContainText("100%"); // Every claim went straight through.
  await expect(row).toContainText("1.90 of 3");
  await expect(row).toContainText("$0.002");
  await expect(row).toContainText("12 s");

  await row.getByRole("link").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    `Evaluation ${String(run_id)}: Held-out set, tiny claims`,
  );
  await expect(page.getByRole("rowheader")).toHaveCount(5);
  await expect(page.getByRole("cell", { name: "Not graded" })).toHaveCount(1);
  const graded = "B Same grounds: yes Same section: no";
  await expect(page.getByRole("cell", { name: graded })).toHaveCount(4);
  await expect(page.getByLabel("Scores")).toContainText("Judge's cost$0.004");
  await page.getByRole("rowheader").first().getByRole("link").click();
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(decision).toContainText("Approved for $1,250.00");
  await expect(decision.getByRole("button")).toHaveCount(0);

  await page.getByRole("link", { name: "Queue" }).click();
  await expect(page.getByRole("rowheader")).toHaveCount(25);
});
