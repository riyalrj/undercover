import { expect, test, type APIRequestContext } from "@playwright/test";
import { agent, asked } from "./agent";

const DANA = "HND-01";
const ROUND = "/api/rounds/1";
const CHANGE =
  "Compare the date of the incident with the day the policy began.";

interface Copy {
  claim_id: string;
  handler_decision: string;
  handler_payout: number;
}

/** Work every claim of an evaluation as our handlers did, or approve them all. */
async function work(request: APIRequestContext, runId: number, right: boolean) {
  const found = await request.get(`/api/evaluations/${String(runId)}`);
  const { claims } = (await found.json()) as { claims: Copy[] };
  for (const { claim_id, handler_decision, handler_payout } of claims) {
    const worker = agent(request, claim_id);
    await worker.start();
    if (right) await worker.decide(handler_decision, handler_payout);
    else await worker.approve(1250);
  }
  await request.post(`/api/runs/${String(runId)}/finish`);
}

/** Run the evaluations that the round needs next. */
async function evaluate(request: APIRequestContext, right: boolean) {
  for (;;) {
    const next = await request.post(`${ROUND}/evaluations`);
    const { run_id } = (await next.json()) as { run_id: number | null };
    if (run_id === null) return;
    await work(request, run_id, right);
  }
}

test("a round from its start to a new version", async ({ page, request }) => {
  test.slow();
  const open = page.getByRole("region", { name: "The open round" });
  const dialog = page.getByRole("dialog");
  // The other tests spent more on each claim than the usual limit allows a round.
  await page.goto("/#/settings");
  await page.getByLabel("Spending limit for each round").fill("5");
  await page.getByRole("button", { name: "Save changes" }).click();
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(dialog).toBeHidden();

  await page.getByRole("link", { name: "Improvement" }).click();
  await page.getByRole("button", { name: "Start a round" }).click();
  await dialog.getByRole("button", { name: "Start a round" }).click();
  await expect
    .poll(() => asked(request))
    .toContain(`/rounds {"handler_id":"${DANA}"}`);

  await request.post("/api/rounds/record", { data: { handler_id: DANA } });
  await expect(open).toContainText("First evaluations");
  await evaluate(request, false);
  const current = await request.get("/api/configurations/1");
  const { instructions } = (await current.json()) as { instructions: string };
  await request.post(`${ROUND}/proposal`, {
    data: {
      kind: "change",
      text: `${instructions}\n${CHANGE}\n`,
      model: "openai/gpt-6-luna",
      reasoning_effort: "medium",
      reason: "It approved claims that began before the policy did.",
    },
  });

  const proposal = page.getByRole("region", {
    name: "The improver proposes a change",
  });
  await expect(proposal).toContainText(`Added: ${CHANGE}`);
  await expect(proposal).toContainText("low to medium");
  const approve = proposal.getByRole("button", { name: "Approve" });
  await approve.focus();
  await page.keyboard.press("Enter");
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(approve).toBeFocused();

  await approve.click();
  await dialog.getByRole("button", { name: "Approve" }).click();
  const answer = { number: 1, decision: "approve", reason: "" };
  const approval = JSON.stringify({ ...answer, handler_id: DANA });
  await expect
    .poll(() => asked(request))
    .toContain(`/rounds/1/approval ${approval}`);

  await request.post(`${ROUND}/review`, {
    data: { ...answer, handler_id: DANA },
  });
  await expect(proposal).toBeHidden();
  await expect(open).toContainText("The improver is carrying on");
  const decided = page.getByRole("region", { name: "What handlers decided" });
  await expect(decided).toContainText("Approved a new version");
  await expect(decided).toContainText("Dana Whitfield");

  await evaluate(request, true);
  await request.post(`${ROUND}/verdict`);
  await expect(open).toContainText("Version 2 was kept.");
  await request.post(`${ROUND}/finish`, { data: { problem: null } });
  await expect(page.getByRole("heading", { name: "No round" })).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: "Round 1" });
  await expect(row).toContainText("Kept");
  await expect(row).toContainText("100%");
  await expect(
    page.getByRole("link", { name: "Version 2, kept: 100%" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Configuration" }).click();
  const version = page.getByRole("row", { name: /Version 2/ });
  await expect(version).toContainText("Current");
  await expect(page.getByText(CHANGE)).toBeVisible();
});
