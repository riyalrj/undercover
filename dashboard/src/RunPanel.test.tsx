import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { RunPanel } from "./RunPanel";
import { RUN, stubBackend } from "./testing";
import type { Run } from "./types";

const URL = "/api/runs/latest";

async function open(run: Run | null) {
  const replies: Record<string, unknown> = { [URL]: run };
  stubBackend(replies);
  render(<RunPanel />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  return replies;
}

function items() {
  return within(screen.getByRole("list", { name: "To-do list" }))
    .queryAllByRole("listitem")
    .map((item) => item.textContent);
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("says when there has been no run", async () => {
  await open(null);
  expect(
    screen.getByRole("heading", { name: "The agent hasn't run yet" }),
  ).toBeDefined();
});

it("says when the agent is still planning", async () => {
  await open({ ...RUN, todos: [] });
  expect(screen.getByText("It is planning its to-do list.")).toBeDefined();
});

it("shows each item with where it stands", async () => {
  await open(RUN);
  expect(
    screen.getByRole("heading", { name: "The agent is working the queue" }),
  ).toBeDefined();
  expect(items()).toEqual([
    "CLM-1001: flight home canceledDone",
    "CLM-1002: bag two days lateLeft for a handler",
    "CLM-1003: strike in RomeIn progress",
    "CLM-1004: bag left on a trainTo do",
  ]);
  expect(screen.getByText("1 of 4")).toBeDefined();
  expect(screen.getByText("Up to 5")).toBeDefined();
  expect(screen.queryByText("Finished")).toBeNull();
});

it("ticks items off as the agent works, then shows its summary", async () => {
  const replies = await open(RUN);
  const todos = RUN.todos.map((todo) => ({ ...todo, status: "done" as const }));
  replies[URL] = { ...RUN, todos };
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(screen.getByText("4 of 4")).toBeDefined();

  replies[URL] = {
    ...RUN,
    todos,
    summary: "Worked four claims and paid three.",
    finished_at: "2026-12-18T10:20:00+00:00",
  };
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(
    screen.getByRole("heading", { name: "The agent's latest run" }),
  ).toBeDefined();
  expect(screen.getByText("Worked four claims and paid three.")).toBeDefined();
  expect(screen.getByText("Finished")).toBeDefined();
});
