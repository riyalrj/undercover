import { defineConfig } from "@playwright/test";
import { DANA_SIGNED_IN } from "./e2e/signIn";

const BACKEND_URL = "http://127.0.0.1:8100";
const DASHBOARD_URL = "http://localhost:5273";
const AGENT_URL = "http://127.0.0.1:8003";
const AUTH_URL = "http://127.0.0.1:8004";
const JUDGE_URL = "http://127.0.0.1:8005";

// A round makes a new version the current one, so it waits for the other tests.
const ROUND = "round.spec.ts";

// The tests change claims, so they run on their own ports with their own database.
// An empty DATABASE_URL keeps them off Supabase, even if the terminal has one.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: DASHBOARD_URL },
  projects: [
    { name: "sign in", testMatch: "*.setup.ts" },
    {
      name: "dashboard",
      testIgnore: ROUND,
      dependencies: ["sign in"],
      use: { storageState: DANA_SIGNED_IN },
    },
    {
      name: "a round",
      testMatch: ROUND,
      dependencies: ["dashboard"],
      use: { storageState: DANA_SIGNED_IN },
    },
  ],
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8100",
      env: {
        DATABASE_PATH: "e2e/e2e.db",
        DATABASE_URL: "",
        MODEL_NAME: "",
        UNDERCOVER_AGENT: AGENT_URL,
        UNDERCOVER_JUDGE: JUDGE_URL,
        VITE_SUPABASE_URL: AUTH_URL,
      },
      url: `${BACKEND_URL}/api/health`,
      reuseExistingServer: false,
    },
    {
      command: "node e2e/agentService.ts",
      url: AGENT_URL,
      reuseExistingServer: false,
    },
    {
      command: "node e2e/authService.ts",
      url: AUTH_URL,
      reuseExistingServer: false,
    },
    {
      command: "node e2e/judgeService.ts",
      url: JUDGE_URL,
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --port 5273 --strictPort",
      env: {
        BACKEND_URL,
        VITE_SUPABASE_URL: AUTH_URL,
        VITE_SUPABASE_PUBLISHABLE_KEY: "a publishable key",
      },
      url: DASHBOARD_URL,
      reuseExistingServer: false,
    },
  ],
});
