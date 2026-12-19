import type { APIRequestContext, Page } from "@playwright/test";

/** Play the agent's part on one claim, through the API it uses. */
export function agent(request: APIRequestContext, claimId: string) {
  const post = (action: string, data: object) =>
    request.post(`/api/claims/${claimId}/${action}`, { data });
  return {
    start: () => post("start", { thread_id: "end-to-end" }),
    step: (title: string) => post("steps", { steps: [{ title, detail: "" }] }),
    approve: (payout: number) =>
      post("decision", {
        reason: "The wording covers this and the documents support it.",
        policy_section: "10. How we work out your payment",
        decision: "approve",
        payout,
      }),
    pay: (amount: number) => post("payment", { amount }),
    fail: (reason: string) => post("failure", { reason }),
  };
}

export function queueRow(page: Page, claimId: string) {
  return page
    .getByRole("row")
    .filter({ has: page.getByRole("link", { name: claimId }) });
}
