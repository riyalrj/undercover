import { vi } from "vitest";
import type { ClaimSummary } from "./types";

/** Answer requests from a map of paths to replies. A number is an error status. */
export function stubBackend(replies: Record<string, unknown>) {
  const backend = vi.fn((path: string) => {
    const reply = replies[path];
    return Promise.resolve(
      typeof reply === "number"
        ? new Response(null, { status: reply })
        : Response.json(reply),
    );
  });
  vi.stubGlobal("fetch", backend);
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
