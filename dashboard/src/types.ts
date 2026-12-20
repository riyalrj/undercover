export type Status =
  "waiting" | "in_progress" | "awaiting_sign_off" | "decided" | "needs_handler";
export type RunStatus = "running" | "finished" | "stopped";
export type ClaimSet = "evaluation" | "held_out";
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

export interface Claim {
  claim_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: { description: string; category: string; amount: number }[];
  amount_claimed: number;
  documents: { name: string; type: string; content: string }[];
  status: Status;
  failures: number;
  outcome: {
    reason: string;
    policy_section: string;
    decision: Decision;
    payout: number;
    decided_at: string;
  } | null;
  sign_off: { handler_name: string; signed_off_at: string } | null;
  payment: { amount: number; paid_at: string } | null;
  copy_of: { claim_id: string; evaluation_id: number } | null;
}

export interface Policy {
  policy_id: string;
  plan: {
    name: string;
    trip_cancellation_max: number;
    trip_delay_waiting_hours: number;
    trip_delay_max: number;
    baggage_delay_waiting_hours: number;
    baggage_delay_max: number;
    baggage_max: number;
    per_item_limit: number;
    passport_max: number;
    emergency_medical_max: number;
    deductible: number;
  };
  add_ons: {
    name: string;
    effect: string;
    electronics_per_item_limit?: number;
  }[];
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
}

export interface Customer {
  name: string;
  customer_since: string;
  previous_claims: {
    claim_id: string;
    filed_on: string;
    summary: string;
    outcome: string;
    amount_paid: number;
  }[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  step_id: number;
  title: string;
  detail: string;
  created_at: string;
}

export interface RunClaim {
  claim_id: string;
  summary: string;
  status: Status;
  decision: Decision | null;
  payout: number | null;
  started_at: string | null;
  seconds: number;
  cost: number;
}

export interface Summary {
  approved: number;
  declined: number;
  referred: number;
  awaiting_sign_off: { claim_id: string; payout: number }[];
  needs_handler: string[];
  in_progress: string[];
}

export interface Dispatch {
  run_id: number;
  status: RunStatus;
  agents: number;
  version: number;
  model: string;
  reasoning_effort: string;
  started_at: string;
  finished_at: string | null;
  seconds: number | null;
  cost: number;
  claims: RunClaim[];
  summary: Summary | null;
}

export interface Scores {
  decision_accuracy: number;
  accuracy: number;
  grade: number | null;
  cost_of_mistakes: number;
  straight_through_rate: number;
  model_cost_per_claim: number;
  seconds_per_claim: number;
}

export interface EvaluationSummary {
  run_id: number;
  status: RunStatus;
  claim_set: ClaimSet;
  tiny: boolean;
  agents: number;
  round_id: number | null;
  version: number;
  model: string;
  reasoning_effort: string;
  started_at: string;
  finished_at: string | null;
  seconds: number | null;
  claims_worked: number;
  claims_in_total: number;
  judge_cost: number;
  scores: Scores | null;
}

export interface ClaimGrade {
  letter: "F" | "C" | "B" | "A";
  score: number;
  /** How likely it is that the agent gave the same grounds, or the same section. */
  same_grounds: number;
  same_section: number;
}

export interface EvaluatedClaim {
  claim_id: string;
  copy_of: string;
  summary: string;
  status: Status;
  decision: Decision | null;
  payout: number | null;
  reason: string | null;
  handler_decision: Decision;
  handler_payout: number;
  correct: boolean | null;
  cost_of_mistake: number | null;
  grade: ClaimGrade | null;
  started_at: string | null;
  seconds: number;
  cost: number;
}

export interface Evaluation extends EvaluationSummary {
  claims: EvaluatedClaim[];
}

export type VersionStatus = "current" | "replaced" | "rolled_back" | "in_test";

export interface ConfigurationSummary {
  version: number;
  status: VersionStatus;
  model: string;
  reasoning_effort: string;
  based_on: number | null;
  reason: string;
  proposed_by: string;
  approved_by: string | null;
  created_at: string;
  /** The averages over the held-out evaluations that rounds ran on it. */
  held_out: Scores | null;
}

export interface DiffLine {
  kind: "same" | "added" | "removed" | "gap";
  parts: { text: string; changed: boolean }[];
}

export interface Configuration extends ConfigurationSummary {
  instructions: string;
  contents: string;
  before: ConfigurationSummary | null;
  changes: DiffLine[];
}

export interface Margins {
  accuracy: number;
  grade: number;
  cost_per_claim: number;
  seconds_per_claim: number;
}

export interface NewSettings {
  payout_approval_limit: number;
  objectives: { accuracy: number; grade: number };
  noise: Margins;
  tolerance: Margins;
  round_spending_limit: number;
  agents: number;
}

export interface RoundSettings extends NewSettings {
  models: {
    model: string;
    reasoning_efforts: string[];
    input_price: number;
    output_price: number;
  }[];
}

export interface Settings extends RoundSettings {
  changed_at: string;
  changed_by: string | null;
  model_name: string | null;
}

export interface Recipe {
  version: number;
  current: boolean;
  recipe: string;
  reason: string;
  proposed_by: string;
  approved_by: string | null;
  created_at: string;
  changes: DiffLine[];
}

export type Stage =
  | "first_evaluations"
  | "improving"
  | "change_waiting"
  | "evaluations"
  | "verdict"
  | "recipe_waiting"
  | "finished"
  | "stopped";
export type ProposalKind = "change" | "recipe";

export interface Review {
  kind: ProposalKind;
  proposed_reason: string;
  decision: "approve" | "reject";
  reason: string;
  handler_name: string;
  reviewed_at: string;
}

export interface RoundSummary {
  round_id: number;
  stage: Stage;
  recipe_version: number;
  based_on: number;
  version: number | null;
  model: string | null;
  reasoning_effort: string | null;
  reason: string | null;
  held_out_before: Scores | null;
  held_out_after: Scores | null;
  kept: boolean | null;
  why: string | null;
  cost: number;
  spending_limit: number;
  started_by: string;
  started_at: string;
  stopped_by: string | null;
  ended_at: string | null;
  problem: string | null;
  reviews: Review[];
}

export interface Proposal {
  /** Guards against an answer to a proposal that the handler hasn't seen. */
  number: number;
  kind: ProposalKind;
  text: string;
  reason: string;
  model: string | null;
  model_before: string | null;
  reasoning_effort: string | null;
  reasoning_effort_before: string | null;
  changes: DiffLine[];
}

export interface Round extends RoundSummary {
  settings: RoundSettings;
  evaluation: {
    run_id: number;
    number: number;
    claims_worked: number;
    claims_in_total: number;
  } | null;
  proposal: Proposal | null;
}
