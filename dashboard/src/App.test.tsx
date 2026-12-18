import {
  act,
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { WAITING, stubBackend } from "./testing";

const CLAIMS = [
  WAITING,
  { ...WAITING, claim_id: "CLM-1002", status: "in_progress" },
  {
    ...WAITING,
    claim_id: "CLM-1003",
    status: "awaiting_sign_off",
    decision: "approve",
    payout: 3750,
  },
  {
    ...WAITING,
    claim_id: "CLM-1004",
    status: "decided",
    decision: "decline",
    payout: 0,
  },
  {
    ...WAITING,
    claim_id: "CLM-1005",
    status: "decided",
    decision: "refer",
    payout: 0,
  },
  { ...WAITING, claim_id: "CLM-1006", status: "needs_handler" },
];

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

function cells(claimId: string) {
  const row = screen.getByRole("rowheader", { name: claimId }).closest("tr");
  return within(row as HTMLElement)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

it("lists the queue with where each claim stands", async () => {
  stubBackend({ "/api/claims": CLAIMS });
  render(<App />);
  await screen.findByRole("table");
  expect(cells("CLM-1001")).toEqual([
    "Maya Patel",
    "Trip delay",
    "Flight home canceled by the airline",
    "$420.00",
    "Waiting",
    "",
    "",
  ]);
  expect(cells("CLM-1003").slice(4)).toEqual([
    "Waiting for sign-off",
    "Approved",
    "$3,750.00",
  ]);
  expect(cells("CLM-1004").slice(4)).toEqual(["Decided", "Declined", ""]);
  expect(cells("CLM-1005").slice(4)).toEqual(["Decided", "Referred", ""]);
  expect(cells("CLM-1006").slice(4)).toEqual(["Left for a handler", "", ""]);
});

it("counts the claims in each status", async () => {
  stubBackend({ "/api/claims": CLAIMS });
  render(<App />);
  const counts = await screen.findAllByRole("listitem");
  expect(counts.map((item) => item.textContent)).toEqual([
    "Waiting1",
    "In progress1",
    "Waiting for sign-off1",
    "Decided2",
    "Left for a handler1",
  ]);
});

it("picks up changes to the queue", async () => {
  vi.useFakeTimers();
  const replies = { "/api/claims": [WAITING] };
  stubBackend(replies);
  render(<App />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(cells("CLM-1001")[4]).toBe("Waiting");
  replies["/api/claims"] = [{ ...WAITING, status: "in_progress" }];
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(cells("CLM-1001")[4]).toBe("In progress");
});

it("says when the backend is down, and recovers", async () => {
  vi.useFakeTimers();
  const replies: Record<string, unknown> = { "/api/claims": 500 };
  stubBackend(replies);
  render(<App />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByRole("alert").textContent).toContain(
    "Can't reach the claims system",
  );
  replies["/api/claims"] = CLAIMS;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("table")).toBeDefined();
});

it("shows the agent's instructions, read only", async () => {
  const backend = stubBackend({
    "/api/claims": CLAIMS,
    "/api/instructions": {
      queue: "# Running the queue\n\n## The to-do list\n\nKeep it true.\n",
      claim:
        "# Working a claim\n\n## Contents\n\n### The claims manual\n\n9. Repeat claims\n",
    },
  });
  render(<App />);
  await screen.findByRole("table");
  act(() => {
    window.location.hash = "#/instructions";
  });
  expect(
    await screen.findByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.getByText("Repeat claims")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  await waitFor(() => {
    expect(document.title).toBe("Agent instructions | UnderCover");
  });
  expect(backend).toHaveBeenCalledWith("/api/instructions", undefined);
});
