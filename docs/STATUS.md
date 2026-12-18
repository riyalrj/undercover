# Status

The pilot in `docs/PLAN.md` is built. One check is still to do: a run of the agent over all 25 claims. It has worked 8 so far, on free models, before reaching their daily limit. It hasn't run on the default model yet, because the OpenRouter account has no credit.

- `backend/`: the claims, policies, customers and handlers in SQLite, with the API to read them and to start, decide, pay and sign off a claim. A payout over $1,000 can't be paid until a handler signs off
- `agent/`: the UnderCover Agent, which reads a claim, decides it, pays it if it can and reports each step. Its instructions are in `backend/instructions.md`
- `dashboard/`: the queue, with where each claim stands; a page for each claim, with its evidence, the decision, the agent's steps as they happen and the sign-off; and the agent's instructions, read only
- `e2e/`: tests of the whole app, which run beside it on their own ports and database

## Running it

| Command | What it does |
|---|---|
| `npm run dev` | Starts the backend and the dashboard, at http://localhost:5173 |
| `uv run -m agent` | Works every waiting claim in queue order |
| `uv run -m agent CLM-1001` | Works one claim, or repeats one that was left in progress |
| `uv run -m backend.seed` | Resets the queue to 25 waiting claims |
| `npm run check` | Runs every check |

The agent needs the backend running and `OPENROUTER_API_KEY` in `.env`. It uses `openai/gpt-6-luna`, or the model in `MODEL_NAME`, such as `openrouter/free`.

The database is `undercover.db` at the repo root, made the first time the backend starts. The API is described at http://127.0.0.1:8000/docs.
