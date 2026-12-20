import type { APIRequestContext, Page } from "@playwright/test";

/** Play the agent's part on one claim, through the API it uses. */
export function agent(request: APIRequestContext, claimId: string) {
  const post = (action: string, data: object) =>
    request.post(`/api/claims/${claimId}/${action}`, { data });
  const decide = (decision: string, payout: number) =>
    post("decision", {
      reason: "The wording covers this and the documents support it.",
      policy_section: "10. How we work out your payment",
      decision,
      payout,
    });
  return {
    start: () => post("start", { thread_id: "end-to-end" }),
    step: (title: string) => post("steps", { steps: [{ title, detail: "" }] }),
    decide,
    approve: (payout: number) => decide("approve", payout),
    pay: (amount: number) => post("payment", { amount }),
    fail: (reason: string) => post("failure", { reason }),
    spend: (run_id: number, cost: number) =>
      post("work", {
        run_id,
        cost,
        seconds: 12,
        input_tokens: 900,
        output_tokens: 50,
      }),
  };
}

/** List what the backend has asked the agent's service to do. */
export async function asked(request: APIRequestContext) {
  const response = await request.get("http://127.0.0.1:8003/asked");
  return (await response.json()) as string[];
}

export function queueRow(page: Page, claimId: string) {
  return page
    .getByRole("row")
    .filter({ has: page.getByRole("link", { name: claimId }) });
}
