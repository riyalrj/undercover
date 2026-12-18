import { vi } from "vitest";
import type {
  Claim,
  ClaimSummary,
  Customer,
  Handler,
  Policy,
  Run,
} from "./types";

/** Answer requests from a map of paths to replies. A number is an error status. */
export function stubBackend(replies: Record<string, unknown>) {
  const backend = vi.fn((path: string) => {
    const reply = replies[path];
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

export const RUN: Run = {
  run_id: 1,
  max_claims: 5,
  todos: [
    { content: "CLM-1001: flight home canceled", status: "done" },
    { content: "CLM-1002: bag two days late", status: "left_for_handler" },
    { content: "CLM-1003: strike in Rome", status: "in_progress" },
    { content: "CLM-1004: bag left on a train", status: "to_do" },
  ],
  summary: null,
  started_at: "2026-12-18T10:00:00+00:00",
  finished_at: null,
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

export const HANDLERS: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    can_approve_over_limit: true,
  },
  { handler_id: "HND-09", name: "A Trainee", can_approve_over_limit: false },
];
