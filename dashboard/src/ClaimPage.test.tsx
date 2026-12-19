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
import { CLAIM, CUSTOMER, HANDLERS, POLICY, stubBackend } from "./testing";
import type { Claim, Decision, Step } from "./types";

const URL = "/api/claims/CLM-1008";

function outcome(decision: Decision, payout: number): Claim["outcome"] {
  return {
    reason: "The county declared the home uninhabitable.",
    policy_section: "2. Trip Cancellation and Interruption",
    decision,
    payout,
    decided_at: "2026-12-18T10:00:00+00:00",
  };
}

const AWAITING: Claim = {
  ...CLAIM,
  status: "awaiting_sign_off",
  outcome: outcome("approve", 2240),
};
const SIGNED: Claim = {
  ...AWAITING,
  status: "in_progress",
  sign_off: {
    handler_name: "Dana Whitfield",
    signed_off_at: "2026-12-18T11:00:00+00:00",
  },
};
const PAID: Claim = {
  ...SIGNED,
  status: "decided",
  payment: { amount: 2240, paid_at: "2026-12-18T11:00:04+00:00" },
};

const FAILED: Step[] = [
  {
    step_id: 1,
    title: "Couldn't finish, so back in the queue",
    detail: "TimeoutError: no reply",
    created_at: "2026-12-18T10:00:00+00:00",
  },
];

async function open(claim: Claim, more: Record<string, unknown> = {}) {
  const replies: Record<string, unknown> = {
    [URL]: claim,
    [`${URL}/policy`]: POLICY,
    [`${URL}/customer`]: CUSTOMER,
    [`${URL}/steps`]: [],
    "/api/handlers": HANDLERS,
    ...more,
  };
  const backend = stubBackend(replies);
  window.location.hash = "#/claims/CLM-1008";
  render(<App />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  return { backend, replies };
}

function decision() {
  return within(screen.getByRole("region", { name: "Decision" }));
}

async function chooseAndSignOff() {
  fireEvent.change(screen.getByLabelText("Your name"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off $2,240.00" }));
  await act(() => vi.advanceTimersByTimeAsync(0));
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

it("shows the claim in full", async () => {
  await open(CLAIM);
  expect(
    screen.getByRole("heading", { level: 1, name: CLAIM.summary }),
  ).toBeDefined();
  expect(screen.getByText(CLAIM.story)).toBeDefined();
  expect(screen.getByRole("cell", { name: "Prepaid hotel" })).toBeDefined();
  expect(screen.getByText("The dwelling is uninhabitable.")).toBeDefined();
  expect(screen.getByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText(/Electronics Plus.*\$1,200\.00/)).toBeDefined();
  expect(screen.getByRole("cell", { name: "CLM-0238" })).toBeDefined();
});

it("says when a claim hasn't been started", async () => {
  await open(CLAIM);
  expect(decision().getByText("No decision yet")).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when a claim will be tried again", async () => {
  await open({ ...CLAIM, failures: 1 }, { [`${URL}/steps`]: FAILED });
  expect(decision().getByText("No decision yet")).toBeDefined();
  expect(decision().getByRole("status").textContent).toContain(
    "back in the queue to be tried again",
  );
  expect(decision().getByText("TimeoutError: no reply")).toBeDefined();
});

it("says when a claim is left for a handler, and why", async () => {
  await open(
    { ...CLAIM, status: "needs_handler", failures: 2 },
    { [`${URL}/steps`]: FAILED },
  );
  expect(
    decision().getByRole("heading", { name: "Left for a handler" }),
  ).toBeDefined();
  expect(decision().getByRole("status").textContent).toContain("in 2 tries");
  expect(decision().getByText("TimeoutError: no reply")).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("follows the agent while it works", async () => {
  const { replies } = await open({ ...CLAIM, status: "in_progress" });
  expect(
    decision().getByText("The agent is working on this claim"),
  ).toBeDefined();
  expect(decision().getByRole("status").textContent).toBe("Starting");

  const created_at = "2026-12-18T10:00:00+00:00";
  replies[`${URL}/steps`] = [
    { step_id: 1, title: "Read the claim", detail: "", created_at },
    {
      step_id: 2,
      title: "Read the claim: result",
      detail: '{"claim_id":"CLM-1008"}',
      created_at,
    },
    { step_id: 3, title: "Message", detail: "Not {json", created_at },
  ];
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(decision().getByRole("status").textContent).toBe("Message");
  expect(screen.getByText('{ "claim_id": "CLM-1008" }')).toBeDefined();
  expect(screen.getByText("Not {json")).toBeDefined();

  replies[URL] = PAID;
  await act(() => vi.advanceTimersByTimeAsync(2000));
  expect(decision().getByText("Approved for $2,240.00")).toBeDefined();
});

it.each([
  ["decline", "Declined"],
  ["refer", "Referred to a handler"],
] as const)("shows a %s with no payment", async (choice, headline) => {
  await open({ ...CLAIM, status: "decided", outcome: outcome(choice, 0) });
  expect(decision().getByRole("heading", { name: headline })).toBeDefined();
  expect(
    decision().getByText("2. Trip Cancellation and Interruption"),
  ).toBeDefined();
  expect(decision().queryByText("Payment")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows an approval that isn't paid yet", async () => {
  await open({
    ...CLAIM,
    status: "in_progress",
    outcome: outcome("approve", 420),
  });
  expect(decision().getByText(/^Not paid yet/)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});

it("signs off a large payout", async () => {
  const { backend, replies } = await open(AWAITING);
  expect(
    decision().getByText("Waiting for sign-off", { selector: "dd" }),
  ).toBeDefined();
  expect(
    screen.getAllByRole("option").map((option) => option.textContent),
  ).toEqual(["Choose your name", "Dana Whitfield"]);

  replies[`${URL}/sign-off`] = SIGNED;
  replies[URL] = SIGNED;
  await chooseAndSignOff();
  expect(backend).toHaveBeenCalledWith(
    `${URL}/sign-off`,
    expect.objectContaining({
      method: "POST",
      body: '{"handler_id":"HND-01"}',
    }),
  );
  expect(decision().getByText(/^Dana Whitfield, December 18/)).toBeDefined();
  expect(
    decision().getByText("Not paid yet. The agent pays it next."),
  ).toBeDefined();
  expect(screen.getByText("In progress")).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();

  replies[URL] = PAID;
  await act(() => vi.advanceTimersByTimeAsync(1000));
  expect(decision().getByText(/^Paid \$2,240\.00, December 18/)).toBeDefined();
  expect(screen.getByText("Decided", { selector: ".status" })).toBeDefined();
});

it("needs a name before it signs off", async () => {
  const { backend } = await open(AWAITING);
  fireEvent.click(screen.getByRole("button"));
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(backend).not.toHaveBeenCalledWith(
    `${URL}/sign-off`,
    expect.anything(),
  );
});

it("explains a refused sign-off", async () => {
  const { replies } = await open(AWAITING);
  replies[`${URL}/sign-off`] = Response.json(
    { detail: "This claim isn't waiting for sign-off." },
    { status: 409 },
  );
  await chooseAndSignOff();
  expect(screen.getByRole("alert").textContent).toBe(
    "This claim isn't waiting for sign-off.",
  );
});

it("opens a claim from the queue", async () => {
  await open(CLAIM, {
    "/api/claims": [
      { ...CLAIM, customer_name: "Dorothy Gale", decision: null, payout: null },
    ],
  });
  act(() => {
    window.location.hash = "#/";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(
    screen.getByRole("link", { name: "CLM-1008" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1008");
});

it("shows an evaluation's copy with no way to sign it off", async () => {
  await open({
    ...AWAITING,
    copy_of: { claim_id: "CLM-1108", evaluation_id: 4 },
  });
  expect(screen.getByText(/This is a copy of CLM-1108/)).toBeDefined();
  const link = screen.getByRole("link", { name: "evaluation 4" });
  expect(link.getAttribute("href")).toBe("#/evaluations/4");
  const decision = screen.getByRole("region", { name: "Decision" });
  expect(decision.textContent).toContain("Approved for $2,240.00");
  expect(decision.textContent).toContain("a real claim would wait");
  expect(within(decision).queryByRole("button")).toBeNull();
});
