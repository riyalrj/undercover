# Status

The pilot is being built to `docs/PLAN.md`. Phases 1 and 2 are done.

- `backend/`: the claims, policies, customers and handlers in SQLite, with the API to read them and to start, decide, pay and sign off a claim. A payout over $1,000 can't be paid until a handler signs off
- `agent/`: still the hello-world skeleton
- `dashboard/`: still one page that shows whether the backend is up
- `e2e/`: one test of that page

## Running it

| Command | What it does |
|---|---|
| `npm run dev` | Starts the backend and the dashboard, at http://localhost:5173 |
| `uv run -m backend.seed` | Resets the queue to 25 waiting claims |
| `npm run check` | Runs every check |

The database is `undercover.db` at the repo root, made the first time the backend starts. The API is described at http://127.0.0.1:8000/docs.
