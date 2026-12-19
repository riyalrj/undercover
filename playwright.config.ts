import { defineConfig } from "@playwright/test";

const BACKEND_URL = "http://127.0.0.1:8100";
const DASHBOARD_URL = "http://localhost:5273";
const AGENT_URL = "http://127.0.0.1:8003";

// The tests change claims, so they run on their own ports with their own database.
// An empty DATABASE_URL keeps them off Supabase, even if the terminal has one.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: DASHBOARD_URL },
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8100",
      env: {
        DATABASE_PATH: "e2e/e2e.db",
        DATABASE_URL: "",
        UNDERCOVER_AGENT: AGENT_URL,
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
      command: "npx vite dashboard --port 5273 --strictPort",
      env: { BACKEND_URL },
      url: DASHBOARD_URL,
      reuseExistingServer: false,
    },
  ],
});
