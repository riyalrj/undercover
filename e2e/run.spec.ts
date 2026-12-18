import { expect, test } from "@playwright/test";

test("the queue page follows a run", async ({ page, request }) => {
  await page.goto("/");
  const panel = page.getByRole("region", { name: "The agent's run" });
  await expect(panel).toContainText("The agent hasn't run yet");

  const started = await request.post("/api/runs", { data: { max_claims: 2 } });
  const { run_id } = (await started.json()) as { run_id: number };
  const url = `/api/runs/${String(run_id)}`;
  const write = (first: string, second: string) =>
    request.put(`${url}/todos`, {
      data: {
        todos: [
          { content: "CLM-1011: late ferry", status: first },
          { content: "CLM-1012: lost hat", status: second },
        ],
      },
    });
  await expect(panel).toContainText("The agent is working the queue");
  await expect(panel).toContainText("Up to 2");

  const items = panel.getByRole("listitem");
  await write("in_progress", "to_do");
  await expect(items).toHaveText([/In progress$/, /To do$/]);
  await write("done", "in_progress");
  await expect(items).toHaveText([/Done$/, /In progress$/]);
  await write("done", "left_for_handler");
  await expect(items).toHaveText([/Done$/, /Left for a handler$/]);
  await expect(panel).toContainText("1 of 2");

  const summary = "I worked two claims. One needs a handler.";
  await request.post(`${url}/finish`, { data: { summary } });
  await expect(panel).toContainText("The agent's latest run");
  await expect(panel).toContainText(summary);
});
