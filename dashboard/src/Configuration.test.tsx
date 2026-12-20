import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { SETTINGS, VERSION_1, VERSION_2, stubBackend } from "./testing";
import { AFTER } from "./testingRounds";

async function settle() {
  await act(() => vi.advanceTimersByTimeAsync(0));
}

async function open(hash: string, replies: Record<string, unknown> = {}) {
  window.location.hash = hash;
  stubBackend({
    "/api/configurations": [{ ...VERSION_2, held_out: AFTER }, VERSION_1],
    "/api/configurations/1": VERSION_1,
    "/api/configurations/2": VERSION_2,
    "/api/settings": SETTINGS,
    ...replies,
  });
  render(<App />);
  await settle();
  await settle();
}

function rowOf(link: string) {
  const row = screen.getByRole("link", { name: link }).closest("tr");
  return within(row as HTMLElement)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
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

it("lists every version, and shows the current one in full", async () => {
  await open("#/configuration");
  expect(document.title).toBe("Configuration | UnderCover");
  expect(screen.getByRole("link", { current: "page" }).textContent).toBe(
    "Configuration",
  );
  expect(rowOf("Version 2")).toEqual([
    "Current",
    "openai/gpt-6-luna, medium",
    "It approved a claim that was filed too late.",
    "80%",
    "1.50 of 3",
    "Dana Whitfield",
  ]);
  expect(rowOf("Version 1")).toEqual([
    "Replaced",
    "openai/gpt-6-luna, low",
    "The claim agent as our team wrote it.",
    "Not evaluated",
    "Not evaluated",
    "",
  ]);
  expect(screen.getByText("Check the filing date.")).toBeDefined();
  expect(screen.getByText("Repeat claims")).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByText(/MODEL_NAME/)).toBeNull();
});

it("says when MODEL_NAME takes the place of every version's model", async () => {
  await open("#/configuration", {
    "/api/settings": { ...SETTINGS, model_name: "openrouter/free" },
  });
  expect(screen.getByText(/works with openrouter\/free/)).toBeDefined();
});

it("shows what a version changed, and which one it was made from", async () => {
  await open("#/configuration/2");
  expect(
    screen.getByRole("heading", { name: "What it changed from version 1" }),
  ).toBeDefined();
  const changed = screen.getByRole("region", { name: "What it changed" });
  const facts = [...changed.querySelectorAll("dd")].map((dd) => dd.textContent);
  expect(facts).toEqual(["openai/gpt-6-luna, as before", "low to medium"]);
  const lines = within(changed).getAllByRole("listitem");
  expect(lines.map((line) => line.textContent)).toEqual([
    "# Working a claim",
    "Removed: Check the dates.",
    "Added: Check the filing date.",
    "3 unchanged lines",
  ]);
  const marked = [...changed.querySelectorAll("mark")];
  expect(marked.map((mark) => mark.textContent)).toEqual([
    "dates.",
    "filing date.",
  ]);
});

it("shows how a version scored on the held-out claims", async () => {
  await open("#/configuration/2", {
    "/api/configurations/2": { ...VERSION_2, held_out: AFTER },
  });
  expect(
    screen.getByRole("heading", { name: /^Held-out scores/ }),
  ).toBeDefined();
  const grade = screen.getByText("Average grade");
  expect(grade.nextElementSibling?.textContent).toBe("1.50 of 3");
  const back = screen.getByRole("link", { name: "All versions" });
  expect(back.getAttribute("href")).toBe("#/configuration");
});

it("shows the first version, which changed nothing", async () => {
  await open("#/configuration/1");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Version 1",
  );
  expect(screen.queryByText(/What it changed/)).toBeNull();
  expect(screen.getByText("Our team")).toBeDefined();
  expect(screen.getByText("Check the dates.")).toBeDefined();
});

it("shows a list's dash as a bullet, and leaves out empty lines", async () => {
  const line = (text: string) => ({ parts: [{ text, changed: false }] });
  await open("#/configuration/2", {
    "/api/configurations/2": {
      ...VERSION_2,
      changes: [
        { kind: "same", ...line("- Read the claim.") },
        { kind: "same", ...line("") },
        { kind: "removed", ...line("  * Guess.") },
        { kind: "removed", ...line("") },
      ],
    },
  });
  const changed = screen.getByRole("region", { name: "What it changed" });
  const lines = within(changed).getAllByRole("listitem");
  expect(lines.map((each) => each.textContent)).toEqual([
    "\u2022 Read the claim.",
    "Removed:   \u2022 Guess.",
    "Removed: ",
  ]);
});

it("says when a version made no change to the instructions", async () => {
  await open("#/configuration/2", {
    "/api/configurations/2": { ...VERSION_2, changes: [] },
  });
  expect(screen.getByText("The text is the same in both.")).toBeDefined();
});

it("says when a version isn't there", async () => {
  const detail = "There is no version 9.";
  await open("#/configuration/9", {
    "/api/configurations/9": Response.json({ detail }, { status: 404 }),
  });
  expect(screen.getByRole("alert").textContent).toBe(detail);
});

it("shows that a page is on its way", async () => {
  await open("#/configuration", {
    "/api/configurations": new Promise(() => undefined),
  });
  expect(screen.getByRole("status").textContent).toBe("Loading");
});
