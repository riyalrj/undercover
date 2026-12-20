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
import {
  MARCUS,
  SCORES,
  SETTINGS,
  VERSION_1,
  VERSION_2,
  stubBackend,
  stubDialogs,
} from "./testing";
import {
  AFTER,
  CHANGE_WAITING,
  FINISHED,
  IN_TEST,
  JUDGED,
  NOTHING_TRIED,
  OPEN,
  RECIPE_1,
  RECIPE_2,
  RECIPE_WAITING,
} from "./testingRounds";
import type { Round } from "./types";

async function settle(milliseconds = 0) {
  await act(() => vi.advanceTimersByTimeAsync(milliseconds));
}

async function open(
  round: Round | null,
  more: Record<string, unknown> = {},
  hash = "#/improvement",
) {
  window.location.hash = hash;
  const replies: Record<string, unknown> = {
    "/api/rounds": round ? [round, NOTHING_TRIED] : [],
    "/api/rounds/5": round,
    "/api/rounds/5/approval": {},
    "/api/rounds/5/stop": {},
    "/api/recipes": [RECIPE_2, RECIPE_1],
    "/api/settings": SETTINGS,
    "/api/configurations": [
      { ...VERSION_2, held_out: AFTER },
      { ...VERSION_1, held_out: SCORES },
    ],
    ...more,
  };
  const backend = stubBackend(replies);
  render(<App />);
  await settle();
  await settle();
  return { replies, backend };
}

async function press(name: string, where: HTMLElement = document.body) {
  fireEvent.click(within(where).getByRole("button", { name }));
  await settle();
}

const region = (name: string | RegExp) => screen.getByRole("region", { name });
const button = (name: string) => screen.queryByRole("button", { name });
const refusal = (detail: string) => Response.json({ detail }, { status: 409 });

function fact(name: string, where: HTMLElement = document.body) {
  const term = within(where).getByText(name, { selector: "dt" });
  return term.nextElementSibling?.textContent;
}

/** What the browser sent to the backend, apart from what it asked to read. */
function sent(backend: ReturnType<typeof stubBackend>) {
  return backend.mock.calls
    .map((call) => call as unknown as [string, RequestInit | undefined])
    .filter(([, init]) => init?.method === "POST")
    .map(([path, init]) => [path, JSON.parse(init?.body as string) as unknown]);
}

beforeEach(() => {
  vi.useFakeTimers();
  stubDialogs();
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

it.each<[string, Round, string, RegExp]>([
  [
    "First evaluations",
    OPEN,
    "First evaluations",
    /needs scores to compare a change with\. Evaluation 2 of 3 has worked 14 of 25/,
  ],
  [
    "The change",
    { ...OPEN, stage: "improving", evaluation: null },
    "Improver working",
    /reading the results and writing a change/,
  ],
  [
    "Approval",
    CHANGE_WAITING,
    "Change waiting for approval",
    /waits until a handler approves or rejects its change/,
  ],
  [
    "Evaluations",
    { ...IN_TEST, stage: "improving", evaluation: null },
    "Improver working",
    /carrying on with its recipe/,
  ],
  [
    "Evaluations",
    IN_TEST,
    "Evaluations",
    /Version 2 is being tested on both sets of claims\. Evaluation 2 of 3/,
  ],
  ["Verdict", JUDGED, "Verdict", /Version 2 was kept\. Accuracy improved/],
  [
    "New recipe",
    RECIPE_WAITING,
    "Recipe waiting for approval",
    /approves or rejects its new recipe/,
  ],
  [
    "New recipe",
    { ...JUDGED, stage: "improving" },
    "Improver working",
    /carrying on with its recipe/,
  ],
])("shows a round at %s", async (step, round, stage, sentence) => {
  await open(round);
  const panel = region("The open round");
  const now = within(panel)
    .getAllByRole("listitem")
    .filter((item) => item.getAttribute("aria-current") === "step");
  expect(now.map((item) => item.textContent)).toEqual([step]);
  expect(fact("Stage", panel)).toBe(stage);
  expect(fact("Spent", panel)).toBe("$0.0210 of $0.50");
  expect(within(panel).getByText(sentence)).toBeDefined();
  expect(button("Start a round")).toBeNull();
});

it("says what a round is for before there has been one", async () => {
  await open(null, {
    "/api/recipes": [{ ...RECIPE_1, current: true }],
    "/api/configurations": [{ ...VERSION_1, status: "current" }],
  });
  expect(document.title).toBe("Improvement | UnderCover");
  expect(screen.getByRole("link", { current: "page" }).textContent).toBe(
    "Improvement",
  );
  expect(screen.getByText("There hasn't been a round yet")).toBeDefined();
  expect(
    screen.getByText(/appears here once a round has evaluated it/),
  ).toBeDefined();
  expect(screen.queryByText("Rounds so far")).toBeNull();
  expect(screen.getByRole("link", { name: "Recipe version 1" })).toBeDefined();
});

it("starts a round once the handler confirms it", async () => {
  const { backend, replies } = await open(null);
  await press("Start a round");
  const dialog = screen.getByRole("dialog");
  expect(dialog.textContent).toContain("can spend up to $0.50");
  expect(sent(backend)).toEqual([]);
  await press("Start a round", dialog);
  expect(sent(backend)).toEqual([["/api/rounds", {}]]);
  expect(screen.queryByRole("dialog")).toBeNull();

  replies["/api/rounds"] = [OPEN];
  replies["/api/rounds/5"] = OPEN;
  await settle(2000);
  await settle();
  expect(region("The open round")).toBeDefined();
});

it("says why a round can't start", async () => {
  const { replies } = await open(null);
  await press("Start a round");
  const why =
    "The agent is already working through a dispatch. Try again when it finishes.";
  replies["/api/rounds"] = refusal(why);
  const dialog = screen.getByRole("dialog");
  await press("Start a round", dialog);
  expect(within(dialog).getByRole("alert").textContent).toBe(why);
});

it("shows the improver's reason and what it would change", async () => {
  await open(CHANGE_WAITING);
  const panel = region("The improver proposes a change");
  expect(
    within(panel).getByText("It approved a claim that was filed too late."),
  ).toBeDefined();
  expect(fact("Model", panel)).toBe("openai/gpt-6-luna, as before");
  expect(fact("Reasoning effort", panel)).toBe("low to medium");
  const lines = within(panel).getAllByRole("listitem");
  expect(lines.map((line) => line.textContent)).toContain(
    "Added: Check the filing date.",
  );
});

it("approves a change once the handler confirms it", async () => {
  const { backend, replies } = await open(CHANGE_WAITING);
  await press("Approve");
  const dialog = screen.getByRole("dialog");
  expect(dialog.textContent).toContain("only if our rule keeps it");
  expect(sent(backend)).toEqual([]);
  replies["/api/rounds/5"] = IN_TEST;
  await press("Approve", dialog);
  await settle();
  expect(sent(backend)).toEqual([
    ["/api/rounds/5/approval", { number: 1, decision: "approve", reason: "" }],
  ]);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(button("Approve")).toBeNull();
  expect(region("What handlers decided").textContent).toContain(
    "Approved a new version",
  );
});

it("needs a reason to reject a proposal", async () => {
  const { backend } = await open(RECIPE_WAITING);
  expect(screen.queryByText("Model", { selector: "dt" })).toBeNull();
  await press("Reject");
  const dialog = screen.getByRole("dialog");
  await press("Reject", dialog);
  expect(within(dialog).getByRole("alert").textContent).toBe(
    "Say why, so that the improver can do better.",
  );
  expect(sent(backend)).toEqual([]);

  fireEvent.change(within(dialog).getByLabelText("Your reason"), {
    target: { value: " Keep the first step. " },
  });
  await press("Reject", dialog);
  expect(sent(backend)).toEqual([
    [
      "/api/rounds/5/approval",
      { number: 2, decision: "reject", reason: "Keep the first step." },
    ],
  ]);
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("shows why the agent's service refused an approval", async () => {
  const why =
    "The agent is already working through an evaluation. Try again when it finishes.";
  await open(CHANGE_WAITING, { "/api/rounds/5/approval": refusal(why) });
  await press("Approve");
  const dialog = screen.getByRole("dialog");
  await press("Approve", dialog);
  expect(within(dialog).getByRole("alert").textContent).toBe(why);
  await press("Cancel", dialog);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(region("The improver proposes a change")).toBeDefined();
});

it.each<[string, Round, string]>([
  ["before a change", OPEN, "The current version stays as it is."],
  ["before the verdict", IN_TEST, "it will be rolled back, and version 1"],
  ["after the verdict", JUDGED, "The verdict on version 2 stands."],
])("says what stopping a round does %s", async (_, round, sentence) => {
  const { backend } = await open(round);
  await press("Stop the round");
  const dialog = screen.getByRole("dialog");
  expect(dialog.textContent).toContain(sentence);
  await press("Stop the round", dialog);
  expect(sent(backend)).toEqual([["/api/rounds/5/stop", {}]]);
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("shows Marcus everything, and what needs another handler", async () => {
  await open(CHANGE_WAITING, { "/api/me": MARCUS });
  expect(
    screen.getByText(/That needs a handler who can sign off payouts over/),
  ).toBeDefined();
  expect(region("The improver proposes a change")).toBeDefined();
  for (const name of ["Approve", "Reject", "Stop the round"])
    expect(button(name)).toBeNull();

  cleanup();
  await open(FINISHED, { "/api/me": MARCUS });
  expect(button("Start a round")).toBeNull();
});

it.each<[string, Partial<Round>, string]>([
  [
    "finished",
    {},
    "Round 5 finished. Version 2 was kept. Accuracy improved by more than the noise.",
  ],
  [
    "failed",
    { stage: "stopped", problem: "The model isn't there.", kept: false },
    "Round 5 stopped. The model isn't there. Version 2 was rolled back. Accuracy improved by more than the noise.",
  ],
  [
    "was stopped",
    { stage: "stopped", stopped_by: "Dana Whitfield", version: null },
    "Round 5 was stopped by Dana Whitfield.",
  ],
  [
    "tried nothing",
    { version: null, kept: null, why: null },
    "Round 5 finished. The improver found nothing to change.",
  ],
])("says how the last round ended when it %s", async (_, ended, sentence) => {
  await open({ ...FINISHED, ...ended });
  expect(region("Start a round").querySelector("p")?.textContent).toBe(
    sentence,
  );
});

it("lists the rounds with the same numbers as the charts", async () => {
  await open(FINISHED);
  const row = (name: string) =>
    within(
      screen.getByRole("link", { name }).closest("tr") as HTMLElement,
    ).getAllByRole("cell");
  expect(row("Round 5").map((cell) => cell.textContent)).toEqual([
    "Version 2openai/gpt-6-luna, medium",
    "It approved a claim that was filed too late.",
    "80%from 25%",
    "1.50 of 3from 1.07 of 3",
    "KeptAccuracy improved by more than the noise.",
    "$0.0210",
  ]);
  expect(row("Round 4").map((cell) => cell.textContent)).toEqual([
    "",
    "",
    "",
    "",
    "No version tried",
    "$0.0210",
  ]);

  const points = within(region(/How each version scored/))
    .getAllByRole("link")
    .map((point) => [point.getAttribute("aria-label"), point.textContent]);
  expect(points).toEqual([
    ["Version 1, kept: 25%", "25%"],
    ["Version 2, kept: 80%", "80%"],
    ["Version 1, kept: 1.07", "1.07"],
    ["Version 2, kept: 1.50", "1.50"],
  ]);
});

it("marks a version that was rolled back, and says more on focus", async () => {
  const rolledBack = { ...VERSION_2, version: 3, held_out: SCORES };
  await open(FINISHED, {
    "/api/configurations": [
      { ...rolledBack, version: 4, held_out: null },
      { ...rolledBack, status: "rolled_back" },
      { ...VERSION_2, held_out: { ...AFTER, grade: null } },
    ],
  });
  const point = screen.getByRole("link", {
    name: "Version 3, rolled back: 25%",
  });
  fireEvent.focus(point);
  expect(document.querySelector(".tip")?.textContent).toBe(
    "25% Version 3, Rolled backopenai/gpt-6-luna, medium",
  );
  fireEvent.blur(point);
  expect(document.querySelector(".tip")).toBeNull();
});

it("charts the newest versions and the current one when there are many", async () => {
  const many = Array.from({ length: 14 }, (_, place) => ({
    ...VERSION_1,
    version: 14 - place,
    status: place === 12 ? "current" : "rolled_back",
    held_out: SCORES,
  }));
  await open(FINISHED, { "/api/configurations": many });
  const charts = within(region(/How each version scored/));
  const points = charts.getAllByRole("link", { name: /: 25%$/ });
  expect(points).toHaveLength(11);
  expect(points[0].getAttribute("aria-label")).toBe("Version 2, kept: 25%");
  expect(charts.getByRole("link", { name: "Every version" })).toBeDefined();
});

it("shows everything that a round did", async () => {
  const cheaper = { ...AFTER, model_cost_per_claim: 0.00156 };
  await open({ ...FINISHED, held_out_after: cheaper }, {}, "#/rounds/5");
  expect(document.title).toBe("Round 5 | UnderCover");
  expect(screen.getByRole("link", { current: "page" }).textContent).toBe(
    "Improvement",
  );
  expect(
    screen.getByText(/Round 5 finished. Version 2 was kept/),
  ).toBeDefined();
  expect(fact("Verdict")).toBe("Kept");
  const scores = screen.getByRole("table", { name: /Held-out scores/ });
  const rows = within(scores).getAllByRole("row");
  expect(rows.map((row) => row.lastElementChild?.textContent)).toEqual([
    "Change",
    "",
    "+55 pointsNoise 10 points, tolerance 10 points",
    "+0.43Noise 0.15 of a grade, tolerance 0.15 of a grade",
    "",
    "",
    "-50%Noise 15%, tolerance 100%",
    "No changeNoise 15%, tolerance 25%",
  ]);
  const used = region("The settings it worked to");
  expect(fact("Objective: least accuracy", used)).toBe("60%");
  expect(
    within(used).getByRole("row", { name: /^Model cost per claim/ })
      .textContent,
  ).toBe("Model cost per claim15%100%");
});

it("shows a round with no version yet, and one that isn't there", async () => {
  const rejected = {
    ...IN_TEST.reviews[0],
    decision: "reject" as const,
    reason: "Too broad.",
  };
  await open({ ...OPEN, reviews: [rejected] }, {}, "#/rounds/5");
  expect(screen.getByText(/What the improver tried/)).toBeDefined();
  expect(screen.queryByRole("table", { name: /Held-out/ })).toBeNull();
  expect(region("What handlers decided").textContent).toContain(
    "The improver: It approved a claim that was filed too late.Dana Whitfield: Too broad.",
  );

  cleanup();
  const missing = { "/api/rounds/5": refusal("There is no round 5.") };
  await open(null, missing, "#/rounds/5");
  expect(screen.getByRole("alert").textContent).toBe("There is no round 5.");
});

it("says when a version had no held-out scores", async () => {
  const untested = { held_out_after: null, kept: null, why: null };
  const round = { ...FINISHED, ...untested };
  await open(round, {}, "#/rounds/5");
  expect(fact("Verdict")).toBe("Not yet");
  expect(screen.getAllByText("Not evaluated")).toHaveLength(7);

  cleanup();
  await open(round, {
    "/api/configurations": [
      { ...VERSION_2, status: "rolled_back" },
      { ...VERSION_1, status: "current", held_out: SCORES },
    ],
  });
  expect(screen.getAllByText("Not evaluated")).toHaveLength(2);
  expect(
    screen.getByText(/Rolled back without being evaluated.*version 2\./),
  ).toBeDefined();
});

it("shows a version of the recipe, and what it changed", async () => {
  await open(null, {}, "#/recipes/2");
  expect(document.title).toBe("Recipe version 2 | UnderCover");
  expect(region("What it changed").textContent).toContain(
    "Added: 1. Add a rule for each group.",
  );
  expect(fact("Approved by")).toBe("Dana Whitfield");

  cleanup();
  await open(null, {}, "#/recipes/1");
  expect(screen.queryByRole("region", { name: "What it changed" })).toBeNull();
  expect(screen.getByText("Add a rule for each claim.")).toBeDefined();

  cleanup();
  await open(null, {}, "#/recipes/9");
  expect(screen.getByRole("alert").textContent).toBe(
    "There is no recipe version 9.",
  );
});

it("says when the history can't be loaded", async () => {
  await open(FINISHED, { "/api/recipes": 500 });
  expect(screen.getByRole("alert").textContent).toContain(
    "Can't reach the claims system",
  );
  expect(region("Start a round")).toBeDefined();
});
