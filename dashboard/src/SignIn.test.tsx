import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { SESSION, STORED_SESSION, WAITING, stubBackend } from "./testing";

const AUTH = "https://supabase.test/auth/v1";
const PASSWORD = `${AUTH}/token?grant_type=password`;
const REFRESH = `${AUTH}/token?grant_type=refresh_token`;
const SIGN_OUT = `${AUTH}/logout?scope=local`;

async function settle() {
  await act(() => vi.advanceTimersByTimeAsync(0));
}

/** Open the dashboard with this session in the browser, or with none. */
async function open(replies: Record<string, unknown>, session?: object) {
  const backend = stubBackend({ "/api/claims": [WAITING], ...replies });
  if (session) localStorage.setItem(STORED_SESSION, JSON.stringify(session));
  else localStorage.clear();
  render(<App />);
  await settle();
  return backend;
}

async function fillIn() {
  const fields = {
    "Email address": SESSION.user.email,
    Password: "a password",
  };
  for (const [label, value] of Object.entries(fields))
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await settle();
}

function refusal(status: number, error_code: string, msg: string) {
  return Response.json({ code: status, error_code, msg }, { status });
}

function asksToSignIn() {
  return screen.queryByRole("heading", { name: "Sign in" }) !== null;
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  window.location.hash = "";
});

it("shows only the sign-in page until a handler signs in", async () => {
  window.location.hash = "#/scoreboard";
  const backend = await open({
    [PASSWORD]: SESSION,
    "/api/evaluations": [],
  });
  expect(asksToSignIn()).toBe(true);
  expect(screen.queryByRole("navigation")).toBeNull();
  expect(backend).not.toHaveBeenCalled();

  await fillIn();
  expect(asksToSignIn()).toBe(false);
  expect(screen.getByRole("heading", { name: "Scoreboard" })).toBeDefined();
  const header = screen.getByRole("banner");
  expect(header.textContent).toContain("Dana Whitfield");
});

it("keeps a handler signed in, and signs them out of this browser", async () => {
  const backend = await open({ [SIGN_OUT]: {} }, SESSION);
  expect(screen.getByRole("link", { name: "CLM-1001" })).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await settle();
  expect(asksToSignIn()).toBe(true);
  expect(localStorage.getItem(STORED_SESSION)).toBeNull();
  expect(backend).toHaveBeenCalledWith(SIGN_OUT, expect.anything());
});

it("asks for a new sign-in when a session has ended", async () => {
  const ended = { ...SESSION, expires_at: 1 };
  const problem = refusal(400, "refresh_token_not_found", "Not found");
  await open({ [REFRESH]: problem }, ended);
  expect(asksToSignIn()).toBe(true);
});

it.each([
  [
    "a wrong password",
    refusal(400, "invalid_credentials", "Invalid login credentials"),
    "That email address and password don't match. Check both and try again.",
  ],
  [
    "too many tries",
    refusal(429, "over_request_rate_limit", "Request rate limit reached"),
    "Request rate limit reached",
  ],
])("says what went wrong after %s", async (_, reply, message) => {
  await open({ [PASSWORD]: reply });
  await fillIn();
  expect(screen.getByRole("alert").textContent).toBe(message);
  expect(asksToSignIn()).toBe(true);
  const again = screen.getByRole("button", { name: "Sign in" });
  expect((again as HTMLButtonElement).disabled).toBe(false);
});

it("says when the sign-in service is out of reach", async () => {
  await open({});
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("No network")));
  await fillIn();
  expect(screen.getByRole("alert").textContent).toBe(
    "Can't reach the sign-in service. Check your connection and try again.",
  );
});

it("says when someone who signed in isn't one of our handlers", async () => {
  const detail = "someone@example.com isn't one of our claims handlers.";
  const refused = Response.json({ detail }, { status: 403 });
  await open({ "/api/me": refused }, SESSION);
  expect(screen.getByRole("alert").textContent).toBe(detail);
  expect(screen.queryByRole("navigation")).toBeNull();
  expect(screen.getByRole("button", { name: "Sign out" })).toBeDefined();
});
