export type Status =
  "waiting" | "in_progress" | "awaiting_sign_off" | "decided";
export type Decision = "approve" | "decline" | "refer";

export interface ClaimSummary {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  submitted_on: string;
  amount_claimed: number;
  status: Status;
  decision: Decision | null;
  payout: number | null;
}

export interface Instructions {
  instructions: string;
}
