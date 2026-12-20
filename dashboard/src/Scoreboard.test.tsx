import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { EVALUATION, stubBackend } from "./testing";
import type { Evaluation, EvaluationSummary } from "./types";

async function settle() {
  await act(() => vi.advanceTimersByTimeAsync(0));
}

async function open(hash: string, replies: Record<string, unknown>) {
  window.location.hash = hash;
  const backend = stubBackend(replies);
  render(<App />);
  await settle();
  return backend;
}

async function openScoreboard(evaluations: EvaluationSummary[]) {
  const replies: Record<string, unknown> = { "/api/evaluations": evaluations };
  return { replies, backend: await open("#/scoreboard", replies) };
}

async function openEvaluation(evaluation: Evaluation) {
  await open("#/evaluations/4", { "/api/evaluations/4": evaluation });
}

function cells(row: HTMLElement) {
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

/** Return the row that starts with this link. */
function rowOf(link: string) {
  const row = screen.getByRole("link", { name: link }).closest("tr");
  return row as HTMLElement;
}

const UNFINISHED: Evaluation = {
  ...EVALUATION,
  run_id: 5,
  status: "running",
  claim_set: "evaluation",
  tiny: false,
  finished_at: null,
  seconds: null,
  scores: null,
  claims_worked: 12,
  claims_in_total: 25,
};

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

it("says when there has been no evaluation", async () => {
  await openScoreboard([]);
  expect(
    screen.getByRole("heading", {
      name: "There hasn't been an evaluation yet",
    }),
  ).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
  const current = screen.getByRole("link", { current: "page" });
  expect(current.textContent).toBe("Scoreboard");
});

it("shows every measure of a finished evaluation, with its settings", async () => {
  await openScoreboard([EVALUATION]);
  const row = rowOf("Held-out set, tiny claims");
  expect(cells(row)).toEqual([
    "50%",
    "25%",
    "1.07 of 3",
    "$1,575.50",
    "75%",
    "$0.0031",
    "25 s",
    "1 min 10 s",
  ]);
  expect(within(row).getByRole("rowheader").textContent).toContain(
    "openai/gpt-6-luna, reasoning effort low, 5 at once",
  );
  const link = screen.getByRole("link", { name: "Held-out set, tiny claims" });
  expect(link.getAttribute("href")).toBe("#/evaluations/4");
});

it("shows how far an evaluation has got, and then its scores", async () => {
  const { replies } = await openScoreboard([UNFINISHED]);
  expect(cells(rowOf("Evaluation set"))).toEqual([
    "Working: 12 of 25 claims so far",
  ]);
  replies["/api/evaluations"] = [{ ...UNFINISHED, status: "stopped" }];
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(cells(rowOf("Evaluation set"))).toEqual([
    "Stopped after 12 of 25 claims, so it has no scores",
  ]);
  const { scores, seconds } = EVALUATION;
  replies["/api/evaluations"] = [
    { ...UNFINISHED, status: "finished", scores, seconds },
  ];
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(cells(rowOf("Evaluation set"))).toContain("$1,575.50");
});

it("warns when the scores count claims that weren't worked", async () => {
  const warning = "Only 1 of 4 claims worked. The rest count as referred.";
  const busy = { ...EVALUATION, claims_worked: 1 };
  const { replies } = await openScoreboard([busy, EVALUATION]);
  expect(screen.getAllByText(warning)).toHaveLength(1);
  cleanup();
  replies["/api/evaluations/4"] = busy;
  window.location.hash = "#/evaluations/4";
  render(<App />);
  await settle();
  expect(screen.getByText(warning)).toBeDefined();
});

it("starts an evaluation with the claims and the agents chosen", async () => {
  const { replies, backend } = await openScoreboard([]);
  fireEvent.change(screen.getByLabelText("Claims"), {
    target: { value: "3" },
  });
  fireEvent.change(screen.getByLabelText("Claim agents at once"), {
    target: { value: "5" },
  });
  replies["/api/evaluations"] = null;
  fireEvent.click(screen.getByRole("button", { name: "Start an evaluation" }));
  await settle();
  expect(backend).toHaveBeenCalledWith(
    "/api/evaluations",
    expect.objectContaining({
      method: "POST",
      body: '{"agents":5,"claim_set":"held_out","tiny":true}',
    }),
  );
  expect(screen.getByRole("button", { name: "Starting" })).toBeDefined();
});

it("shows why a start was refused", async () => {
  const { replies } = await openScoreboard([]);
  const detail = "The agent is already working through a dispatch.";
  replies["/api/evaluations"] = Response.json({ detail }, { status: 409 });
  fireEvent.click(screen.getByRole("button", { name: "Start an evaluation" }));
  await settle();
  expect(screen.getByRole("alert").textContent).toBe(detail);
});

it("shows the agent's decisions beside the handlers'", async () => {
  await openEvaluation(EVALUATION);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Evaluation 4: Held-out set, tiny claims",
  );
  const spent = ["$0.0031", "25 s"];
  expect(cells(rowOf("CLM-1101"))).toEqual([
    "Ferry canceled in a storm",
    "Right",
    ...["Approved", "$250.00", "Approved", "$250.00"],
    ...["BSame grounds: yesSame section: yes", "", ...spent],
  ]);
  expect(cells(rowOf("CLM-1102"))).toEqual([
    "Ferry canceled in a stormThe deductible comes off.",
    "Wrong payout",
    ...["Approved", "$224.50", "Approved", "$250.00"],
    ...["FSame grounds: yesSame section: no", "$25.50", ...spent],
  ]);
  expect(cells(rowOf("CLM-1103")).slice(1, 4)).toEqual([
    "Wrong decision",
    "Declined",
    "",
  ]);
  expect(cells(rowOf("CLM-1103"))[6]).toBe("Not graded");
  expect(cells(rowOf("CLM-1104")).slice(1, 8)).toEqual([
    "No decision",
    "",
    "",
    "Approved",
    "$250.00",
    ...["FSame grounds: noSame section: no"],
    "$50.00",
  ]);
  const misses = document.querySelectorAll(".miss");
  expect(misses).toHaveLength(3);
  const link = screen.getByRole("link", { name: "CLM-1102" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1102-E4");
  expect(
    screen.getByText("Straight-through rate").nextElementSibling?.textContent,
  ).toBe("75%");
  expect(screen.getByText("Judge's cost").nextElementSibling?.textContent).toBe(
    "$0.0002",
  );
});

it("says when no claim was graded", async () => {
  const { scores } = EVALUATION;
  const ungraded = scores && { ...scores, grade: null };
  await openScoreboard([{ ...EVALUATION, scores: ungraded }]);
  expect(cells(rowOf("Held-out set, tiny claims"))[2]).toBe("Not graded");
});

it("shows where each claim stands until the agent has decided it", async () => {
  const [first, second] = EVALUATION.claims;
  const waiting = { decision: null, payout: null, correct: null };
  await openEvaluation({
    ...UNFINISHED,
    claims: [
      first,
      { ...second, ...waiting, status: "in_progress", grade: null },
    ],
  });
  expect(
    screen.getByText(
      "The agent is working on this evaluation. Its scores come at the end.",
    ),
  ).toBeDefined();
  expect(cells(rowOf("CLM-1102"))[1]).toBe("In progress");
  expect(screen.queryByText("Not graded")).toBeNull();
  expect(screen.queryByText("Accuracy")).toBeNull();
});

it("says when an evaluation was stopped", async () => {
  await openEvaluation({ ...UNFINISHED, status: "stopped" });
  expect(screen.getByText(/stopped before it finished/)).toBeDefined();
});
