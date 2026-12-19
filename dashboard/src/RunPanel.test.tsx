import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { RunPanel } from "./RunPanel";
import { DISPATCH, stubBackend } from "./testing";
import type { Dispatch, Summary } from "./types";

const URL = "/api/dispatches/latest";

async function open(dispatch: Dispatch | null) {
  const replies: Record<string, unknown> = { [URL]: dispatch };
  const backend = stubBackend(replies);
  render(<RunPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  return { replies, backend };
}

async function start(agents: string) {
  fireEvent.change(screen.getByLabelText("Claim agents at once"), {
    target: { value: agents },
  });
  fireEvent.click(screen.getByRole("button", { name: "Start a dispatch" }));
  await act(() => vi.advanceTimersByTimeAsync(0));
}

function fact(name: string) {
  return screen.getByText(name, { selector: "dt" }).nextElementSibling
    ?.textContent;
}

const SUMMARY: Summary = {
  approved: 2,
  declined: 1,
  referred: 0,
  awaiting_sign_off: [
    { claim_id: "CLM-1003", payout: 2240 },
    { claim_id: "CLM-1008", payout: 1500.5 },
  ],
  needs_handler: ["CLM-1002"],
  in_progress: [],
};

function items() {
  return within(screen.getByRole("list", { name: "Claims in this dispatch" }))
    .queryAllByRole("listitem")
    .map((item) => item.textContent);
}

function heading(name: string) {
  return screen.queryByRole("heading", { name });
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("says when there has been no dispatch", async () => {
  await open(null);
  expect(heading("There hasn't been a dispatch yet")).not.toBeNull();
  expect(screen.queryByRole("list")).toBeNull();
});

it("shows each claim with where it stands, and follows them", async () => {
  const { replies } = await open(DISPATCH);
  expect(heading("The agent is working the queue")).not.toBeNull();
  expect(items()).toEqual([
    "CLM-1001 Flight home canceledDecided",
    "CLM-1002 Bag two days lateIn progress",
    "CLM-1003 Strike in RomeWaiting",
  ]);
  const link = screen.getByRole("link", { name: "CLM-1002" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1002");
  expect(fact("Claims worked")).toBe("1 of 3");
  expect(fact("Model cost")).toBe("$0.0031");
  expect(screen.queryByText("Time")).toBeNull();
  expect(screen.queryByText("Approved")).toBeNull();

  const [first, second, third] = DISPATCH.claims;
  replies[URL] = {
    ...DISPATCH,
    status: "finished",
    finished_at: "2026-12-19T10:01:30+00:00",
    seconds: 94.6,
    cost: 0.0124,
    summary: SUMMARY,
    claims: [
      first,
      { ...second, status: "needs_handler" },
      { ...third, status: "awaiting_sign_off" },
    ],
  };
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(heading("The latest dispatch")).not.toBeNull();
  expect(items()).toEqual([
    "CLM-1001 Flight home canceledDecided",
    "CLM-1002 Bag two days lateLeft for a handler",
    "CLM-1003 Strike in RomeWaiting for sign-off",
  ]);
  const facts = ["Claims worked", "Approved", "Declined", "Referred"];
  expect(facts.map(fact)).toEqual(["3 of 3", "2", "1", "0"]);
  expect(fact("Model cost")).toBe("$0.0124");
  expect(fact("Time")).toBe("1 min 35 s");
  expect(screen.getByLabelText("Still to do").textContent).toBe(
    "Waiting for sign-offCLM-1003 $2,240.00CLM-1008 $1,500.50Left for a handlerCLM-1002",
  );
});

it("says when a dispatch was stopped", async () => {
  const summary = {
    ...SUMMARY,
    awaiting_sign_off: [],
    needs_handler: [],
    in_progress: ["CLM-1002"],
  };
  await open({ ...DISPATCH, status: "stopped", summary });
  expect(heading("The latest dispatch was stopped")).not.toBeNull();
  expect(
    screen.getByText("The next dispatch carries on from where it got to."),
  ).toBeDefined();
  expect(screen.getByLabelText("Still to do").textContent).toBe(
    "In progressCLM-1002",
  );
});

it("starts a dispatch with the number of claim agents chosen", async () => {
  const { replies, backend } = await open(null);
  replies["/api/dispatches"] = null;
  const agents = screen.getByLabelText("Claim agents at once");
  expect((agents as HTMLInputElement).value).toBe("3");
  await start("25");
  expect(backend).toHaveBeenCalledWith(
    "/api/dispatches",
    expect.objectContaining({ method: "POST", body: '{"agents":25}' }),
  );
  const starting = screen.getByRole("button", { name: "Starting" });
  expect((starting as HTMLButtonElement).disabled).toBe(true);

  replies[URL] = DISPATCH;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(heading("The agent is working the queue")).not.toBeNull();
  expect(
    screen.getByRole("button", { name: "Start a dispatch" }),
  ).toBeDefined();
});

it.each([
  [409, "The agent is already working through a dispatch."],
  [503, "The agent's service isn't running, so nothing was started."],
])("shows why a start was refused with %i", async (status, detail) => {
  const { replies } = await open(DISPATCH);
  replies["/api/dispatches"] = Response.json({ detail }, { status });
  await start("3");
  expect(screen.getByRole("alert").textContent).toBe(detail);
  expect(
    screen.getByRole("button", { name: "Start a dispatch" }),
  ).toBeDefined();

  replies[URL] = { ...DISPATCH, status: "finished", summary: SUMMARY };
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.queryByRole("alert")).toBeNull();
});
