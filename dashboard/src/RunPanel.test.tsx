import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { RunPanel } from "./RunPanel";
import { DISPATCH, stubBackend } from "./testing";
import type { Dispatch } from "./types";

const URL = "/api/dispatches/latest";

async function open(dispatch: Dispatch | null) {
  const replies: Record<string, unknown> = { [URL]: dispatch };
  stubBackend(replies);
  render(<RunPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  return replies;
}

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
});

it("shows each claim with where it stands, and follows them", async () => {
  const replies = await open(DISPATCH);
  expect(heading("The agent is working the queue")).not.toBeNull();
  expect(items()).toEqual([
    "CLM-1001 Flight home canceledDecided",
    "CLM-1002 Bag two days lateIn progress",
    "CLM-1003 Strike in RomeWaiting",
  ]);
  const link = screen.getByRole("link", { name: "CLM-1002" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1002");

  const [first, second, third] = DISPATCH.claims;
  replies[URL] = {
    ...DISPATCH,
    status: "finished",
    finished_at: "2026-12-19T10:01:30+00:00",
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
});

it("says when a dispatch was stopped", async () => {
  await open({ ...DISPATCH, status: "stopped" });
  expect(heading("The latest dispatch was stopped")).not.toBeNull();
});
