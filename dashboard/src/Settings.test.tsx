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
import { MARCUS, SETTINGS, stubBackend, stubDialogs } from "./testing";

async function settle() {
  await act(() => vi.advanceTimersByTimeAsync(0));
}

async function open(more: Record<string, unknown> = {}) {
  window.location.hash = "#/settings";
  const replies: Record<string, unknown> = {
    "/api/settings": SETTINGS,
    ...more,
  };
  const backend = stubBackend(replies);
  render(<App />);
  await settle();
  return { replies, backend };
}

function field(name: string | RegExp) {
  return screen.getByRole<HTMLInputElement>("spinbutton", { name });
}

function type(name: string | RegExp, value: string) {
  fireEvent.change(field(name), { target: { value } });
}

async function press(name: string, where: HTMLElement = document.body) {
  fireEvent.click(within(where).getByRole("button", { name }));
  await settle();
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
  delete document.documentElement.dataset.theme;
});

it("shows every setting in the units a handler would use", async () => {
  await open();
  const fields = screen.getAllByRole<HTMLInputElement>("spinbutton");
  expect(fields.map(({ name, value }) => [name, value])).toEqual([
    ["payout_approval_limit", "1000.00"],
    ["objectives.accuracy", "60"],
    ["objectives.grade", "1.00"],
    ["round_spending_limit", "0.50"],
    ["agents", "25"],
    ["noise.accuracy", "10"],
    ["tolerance.accuracy", "10"],
    ["noise.grade", "0.15"],
    ["tolerance.grade", "0.15"],
    ["noise.cost_per_claim", "15"],
    ["tolerance.cost_per_claim", "100"],
    ["noise.seconds_per_claim", "15"],
    ["tolerance.seconds_per_claim", "25"],
  ]);
  expect(field("Time per claim, tolerance").value).toBe("25");
  expect(
    screen.getByText("These are the settings we started with."),
  ).toBeDefined();
  const models = screen.getByRole("region", { name: /Models/ });
  const cells = within(models).getAllByRole("cell");
  expect(cells.map((cell) => cell.textContent)).toEqual([
    "none, low, medium",
    "$0.10",
    "$0.50",
  ]);
});

it("asks before it saves a change, and says what will change", async () => {
  // React reports markup that a real browser refuses, such as a form in a form.
  const report = vi.spyOn(console, "error");
  const { replies, backend } = await open();
  type(/Approval limit/, "500");
  type(/least accuracy/, "65");
  await press("Save changes");
  const dialog = screen.getByRole("dialog");
  const changes = [...dialog.querySelectorAll("dl > div")];
  expect(changes.map((change) => change.textContent)).toEqual([
    "Approval limit$1,000.00 to $500.00",
    "Objective: least accuracy60% to 65%",
  ]);
  expect(backend).not.toHaveBeenCalledWith(
    "/api/settings",
    expect.objectContaining({ method: "PUT" }),
  );

  const { noise, tolerance } = SETTINGS;
  const saved = {
    ...SETTINGS,
    payout_approval_limit: 500,
    objectives: { accuracy: 0.65, grade: 1 },
    changed_at: "2026-12-19T11:00:00+00:00",
    changed_by: "Dana Whitfield",
  };
  replies["/api/settings"] = saved;
  await press("Save changes", dialog);
  const [, put] =
    backend.mock.calls
      .map((call) => call as unknown as [string, RequestInit | undefined])
      .find(([, init]) => init?.method === "PUT") ?? [];
  expect(JSON.parse(put?.body as string)).toMatchObject({
    payout_approval_limit: 500,
    objectives: { accuracy: 0.65, grade: 1 },
    noise,
    tolerance,
    round_spending_limit: 0.5,
    agents: 25,
  });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByText(/Last changed by Dana Whitfield/)).toBeDefined();
  expect(field(/Approval limit/).value).toBe("500.00");
  expect(report).not.toHaveBeenCalled();
});

it("changes nothing when the handler cancels", async () => {
  const { backend } = await open();
  type(/Approval limit/, "500");
  await press("Save changes");
  await press("Cancel", screen.getByRole("dialog"));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(field(/Approval limit/).value).toBe("500");
  expect(backend).not.toHaveBeenCalledWith(
    "/api/settings",
    expect.objectContaining({ method: "PUT" }),
  );
});

it("says when there is nothing to save", async () => {
  await open();
  await press("Save changes");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByText("Nothing has changed yet.")).toBeDefined();
});

it("keeps the dialog open with the reason when a change is refused", async () => {
  const { replies } = await open();
  type(/Approval limit/, "500");
  await press("Save changes");
  const detail = "Your sign-in has ended. Sign in again to do this.";
  replies["/api/settings"] = Response.json({ detail }, { status: 401 });
  const dialog = screen.getByRole("dialog");
  await press("Save changes", dialog);
  expect(within(dialog).getByRole("alert").textContent).toBe(detail);
  const again = within(dialog).getByRole("button", { name: "Save changes" });
  expect((again as HTMLButtonElement).disabled).toBe(false);
});

it("lets Marcus see the settings but not change them", async () => {
  await open({ "/api/me": MARCUS });
  expect(screen.getByText(/you can't change them/)).toBeDefined();
  expect(field(/Approval limit/).matches(":disabled")).toBe(true);
  expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
  const dark = screen.getByRole<HTMLInputElement>("radio", { name: "Dark" });
  expect(dark.matches(":disabled")).toBe(false);
});

it("says when MODEL_NAME leaves only one model", async () => {
  const model = { ...SETTINGS.models[0], model: "openrouter/free" };
  await open({
    "/api/settings": {
      ...SETTINGS,
      models: [model],
      model_name: "openrouter/free",
    },
  });
  expect(screen.getByText(/MODEL_NAME is set/)).toBeDefined();
  expect(screen.getByRole("rowheader", { name: model.model })).toBeDefined();
});

it("changes the look, and remembers it in this browser", async () => {
  await open();
  const look = (name: string) =>
    screen.getByRole<HTMLInputElement>("radio", { name });
  expect(look("Same as the computer").checked).toBe(true);
  fireEvent.click(look("Dark"));
  expect(look("Dark").checked).toBe(true);
  expect(document.documentElement.dataset.theme).toBe("dark");
  cleanup();
  await open();
  expect(look("Dark").checked).toBe(true);
});
