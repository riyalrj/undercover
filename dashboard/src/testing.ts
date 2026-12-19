import { vi } from "vitest";
import type {
  Claim,
  ClaimSummary,
  Customer,
  Dispatch,
  EvaluatedClaim,
  Evaluation,
  Handler,
  Policy,
  RunClaim,
} from "./types";

export const DANA: Handler = {
  handler_id: "HND-01",
  name: "Dana Whitfield",
  role: "Senior Claims Handler",
  can_approve_over_limit: true,
};
export const MARCUS: Handler = {
  handler_id: "HND-02",
  name: "Marcus Oyelaran",
  role: "Claims Handler",
  can_approve_over_limit: false,
};

/** What Supabase Auth gives the browser for someone who has signed in. */
export const SESSION = {
  access_token: "a token for the backend",
  refresh_token: "a refresh token",
  token_type: "bearer",
  expires_in: 3600,
  expires_at: 4102444800,
  user: { id: "a user id", email: "dana.whitfield@undercover.example" },
};
export const STORED_SESSION = "sb-supabase-auth-token";

/**
 * Sign Dana Whitfield in, and answer requests from a map of paths to replies.
 * A number is an error status.
 */
export function stubBackend(replies: Record<string, unknown>) {
  localStorage.setItem(STORED_SESSION, JSON.stringify(SESSION));
  const backend = vi.fn((path: string) => {
    const reply = { "/api/me": DANA, ...replies }[path];
    if (reply instanceof Response) return Promise.resolve(reply);
    return Promise.resolve(
      typeof reply === "number"
        ? new Response(null, { status: reply })
        : Response.json(reply),
    );
  });
  vi.stubGlobal("fetch", backend);
  vi.stubGlobal("scrollTo", vi.fn());
  return backend;
}

export const WAITING: ClaimSummary = {
  claim_id: "CLM-1001",
  customer_name: "Maya Patel",
  claim_type: "trip_delay",
  summary: "Flight home canceled by the airline",
  submitted_on: "2026-06-24",
  amount_claimed: 420,
  status: "waiting",
  decision: null,
  payout: null,
};

export const WORKED: RunClaim = {
  claim_id: "CLM-1001",
  summary: "Flight home canceled",
  status: "decided",
  decision: "approve",
  payout: 420,
  started_at: "2026-12-19T10:00:01+00:00",
  seconds: 24.6,
  cost: 0.0031,
};

const UNTOUCHED: RunClaim = {
  ...WORKED,
  status: "waiting",
  decision: null,
  payout: null,
  started_at: null,
  seconds: 0,
  cost: 0,
};

export const DISPATCH: Dispatch = {
  run_id: 3,
  status: "running",
  agents: 3,
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  started_at: "2026-12-19T10:00:00+00:00",
  finished_at: null,
  seconds: null,
  cost: 0.0031,
  claims: [
    WORKED,
    {
      ...UNTOUCHED,
      claim_id: "CLM-1002",
      summary: "Bag two days late",
      status: "in_progress",
    },
    { ...UNTOUCHED, claim_id: "CLM-1003", summary: "Strike in Rome" },
  ],
  summary: null,
};

export const CLAIM: Claim = {
  claim_id: "CLM-1008",
  claim_type: "trip_cancellation",
  submitted_on: "2026-06-29",
  incident_date: "2026-06-14",
  incident_location: "Liberal, Kansas",
  summary: "Trip to Seattle canceled after a tornado",
  story: "A tornado lifted our farmhouse off its foundation.",
  items: [
    { description: "Prepaid hotel", category: "trip_cost", amount: 2440 },
  ],
  amount_claimed: 2440,
  documents: [
    {
      name: "County notice",
      type: "letter",
      content: "The dwelling is uninhabitable.",
    },
  ],
  status: "waiting",
  failures: 0,
  outcome: null,
  sign_off: null,
  payment: null,
  copy_of: null,
};

export const POLICY: Policy = {
  policy_id: "POL-2008",
  plan: {
    name: "UnderCover Premium",
    trip_cancellation_max: 5000,
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    baggage_delay_waiting_hours: 12,
    baggage_delay_max: 300,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
    deductible: 50,
  },
  add_ons: [
    {
      name: "Electronics Plus",
      effect: "Raises the per-item limit for electronics.",
      electronics_per_item_limit: 1200,
    },
  ],
  purchased_on: "2026-04-17",
  trip: {
    destination: "Seattle, Washington",
    departs_on: "2026-06-20",
    returns_on: "2026-06-27",
    trip_cost: 2800,
  },
  travelers: ["Dorothy Gale"],
};

export const CUSTOMER: Customer = {
  name: "Dorothy Gale",
  customer_since: "2026-04-17",
  previous_claims: [
    {
      claim_id: "CLM-0238",
      filed_on: "2023-05-08",
      summary: "Seven hour delay",
      outcome: "approved",
      amount_paid: 215,
    },
  ],
};

const MATCHED: EvaluatedClaim = {
  claim_id: "CLM-1101-E4",
  copy_of: "CLM-1101",
  summary: "Ferry canceled in a storm",
  status: "decided",
  decision: "approve",
  payout: 250,
  reason: "The wording covers this.",
  handler_decision: "approve",
  handler_payout: 250,
  correct: true,
  cost_of_mistake: 0,
  started_at: "2026-12-19T10:00:01+00:00",
  seconds: 24.6,
  cost: 0.0031,
};

/** An evaluation with a claim that matches, two misses and one with no decision. */
export const EVALUATION: Evaluation = {
  run_id: 4,
  status: "finished",
  claim_set: "held_out",
  tiny: true,
  agents: 5,
  model: "openai/gpt-6-luna",
  reasoning_effort: "low",
  started_at: "2026-12-19T10:00:00+00:00",
  finished_at: "2026-12-19T10:01:10+00:00",
  seconds: 70,
  claims_worked: 4,
  claims_in_total: 4,
  scores: {
    decision_accuracy: 0.5,
    accuracy: 0.25,
    cost_of_mistakes: 1575.5,
    straight_through_rate: 0.75,
    model_cost_per_claim: 0.00312,
    seconds_per_claim: 24.6,
  },
  claims: [
    MATCHED,
    {
      ...MATCHED,
      claim_id: "CLM-1102-E4",
      copy_of: "CLM-1102",
      payout: 224.5,
      correct: false,
      cost_of_mistake: 25.5,
      reason: "The deductible comes off.",
    },
    {
      ...MATCHED,
      claim_id: "CLM-1103-E4",
      copy_of: "CLM-1103",
      decision: "decline",
      payout: 0,
      correct: false,
      cost_of_mistake: 1500,
      reason: "It is excluded.",
    },
    {
      ...MATCHED,
      claim_id: "CLM-1104-E4",
      copy_of: "CLM-1104",
      status: "needs_handler",
      decision: null,
      payout: null,
      reason: null,
      correct: false,
      cost_of_mistake: 50,
    },
  ],
};
