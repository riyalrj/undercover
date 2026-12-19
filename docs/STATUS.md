# Status

The pilot in `docs/PLAN.md`, the agent's harness in `docs/PLAN_HARNESS.md` and the durable state in `docs/PLAN_DURABLE.md` are built. All of it is tested with stub models, and on Supabase and Langfuse with scripted replies. On the free model, a run that was killed during its first claim carried on with it, then worked three more. One check is still to do: a run of five claims on the default model, which needs credit on the OpenRouter account.

- `backend/`: the claims, policies, customers and handlers on Supabase, or in SQLite without it, with the API to read them, to look up the policy wording and the claims manual by section, to work out a payout with our payout rules, and to start, decide, pay and sign off a claim. It also keeps the agent's runs, each with its to-do list and summary. A payout over $1,000 can't be paid until a handler signs off
- `agent/`: the UnderCover Agent, in two parts. The queue agent plans a run as a to-do list, hands over one claim at a time and writes a summary. Before it finishes, code checks that it hasn't missed a claim. A claim agent works one claim from a clean start: it reads the claim, looks up the sections it needs, works out the payout with our rules, decides the claim and reports each step. It is a LangGraph graph that saves its progress on Supabase after every step. It pays an approval straight after the decision, or pauses when the claim needs a sign-off. The agent's service, a small web service of its own, picks a claim back up as soon as a handler signs it off, and pays it. A claim that fails goes back in the queue, and one that fails twice is left for a handler. Its instructions are in `backend/instructions/`. Each claim's work is traced in Langfuse, and its time, tokens and model cost are recorded on our database
- `dashboard/`: the queue, with the agent's to-do list and where each claim stands; a page for each claim, with its evidence, the decision, the agent's steps as they happen and the sign-off; and the agent's instructions for both jobs, read only
- `e2e/`: tests of the whole app, which run beside it on their own ports and database

## Running it

| Command | What it does |
|---|---|
| `npm run dev` | Starts the backend, the agent's service and the dashboard, at http://localhost:5173 |
| `uv run -m agent` | Finishes any claim left partway, then works every waiting claim |
| `uv run -m agent --max-claims 5` | The same, but takes up to five waiting claims and leaves the rest |
| `uv run -m agent CLM-1001` | Works one claim: a waiting one, one left partway or one left for a handler |
| `npm run seed` | Resets the queue on Supabase to 25 waiting claims, and clears the agent's saved progress |
| `npm run check` | Runs every check |

Ctrl-C stops the agent at once. Its progress is saved after every step, so the next run carries on from there.

The agent needs the backend running, and `OPENROUTER_API_KEY` and `DATABASE_URL` in `.env`. It uses `openai/gpt-6-luna`, or the model in `MODEL_NAME`, such as `openrouter/free`. With Langfuse's keys in `.env`, each claim is a session in Langfuse, named after the claim and its thread.

`npm run dev` needs a `.env` file with `OPENROUTER_API_KEY` and `DATABASE_URL`, and uses the Supabase database in its `DATABASE_URL`. Our tables are in the schema `undercover`, made the first time the backend starts. Without `DATABASE_URL`, the database is the SQLite file `undercover.db` at the repo root, which `uv run -m backend.seed` resets. The tests always use SQLite files of their own. The API is described at http://127.0.0.1:8000/docs.

The backend finds the agent's service at the address in `UNDERCOVER_AGENT`, or at http://127.0.0.1:8002.
