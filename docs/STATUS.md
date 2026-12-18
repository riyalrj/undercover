# Status

The pilot in `docs/PLAN.md` is built, and the agent's harness in `docs/PLAN_HARNESS.md` is under way: phases 1 and 2 of 6 are done. The agent hasn't run on the default model yet, because the OpenRouter account has no credit. Free models stop at 50 requests a day.

- `backend/`: the claims, policies, customers and handlers in SQLite, with the API to read them, to look up the policy wording and the claims manual by section, and to start, decide, pay and sign off a claim. A payout over $1,000 can't be paid until a handler signs off
- `agent/`: the UnderCover Agent, which reads a claim, looks up the sections it needs, decides the claim, pays it if it can and reports each step. A claim that fails goes back in the queue, and one that fails twice is left for a handler. Its instructions are in `backend/instructions/`
- `dashboard/`: the queue, with where each claim stands; a page for each claim, with its evidence, the decision, the agent's steps as they happen and the sign-off; and the agent's instructions, read only
- `e2e/`: tests of the whole app, which run beside it on their own ports and database

## Running it

| Command | What it does |
|---|---|
| `npm run dev` | Starts the backend and the dashboard, at http://localhost:5173 |
| `uv run -m agent` | Works every waiting claim in queue order |
| `uv run -m agent CLM-1001` | Works one claim, including one left for a handler |
| `uv run -m backend.seed` | Resets the queue to 25 waiting claims |
| `npm run check` | Runs every check |

The agent needs the backend running and `OPENROUTER_API_KEY` in `.env`. It uses `deepseek/deepseek-v4.1-flash`, or the model in `MODEL_NAME`, such as `openrouter/free`.

The database is `undercover.db` at the repo root, made the first time the backend starts. The API is described at http://127.0.0.1:8000/docs.
