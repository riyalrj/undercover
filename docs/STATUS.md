# Status

The pilot in `docs/PLAN.md`, the agent's harness in `docs/PLAN_HARNESS.md`, the durable state in `docs/PLAN_DURABLE.md`, the swarm in `docs/PLAN_SWARM.md` and the improver in `docs/PLAN_IMPROVE.md` are built. All of it is tested with stub models, and on Supabase and Langfuse with scripted replies, with up to 25 claims at once. Those live runs signed in through the tests' stand-in, so the sign-in on Supabase itself is still to check.

Still to do:

- The setup for the sign-in in the last section of `labs/week2day5.ipynb`: the three handlers as users in Supabase, and `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `HANDLER_PASSWORD` in `.env`. Until then nobody can get past the sign-in page
- Signing in, out and staying signed in on Supabase, once that is set up
- The dispatches, evaluations and rounds on the default model, which need credit on the OpenRouter account
- A full evaluation on the free model. The first one ran out of free requests after one claim of five, so its scores say little
- A sign-off is paid in 3 to 5 seconds, but took 7 with 25 claims at work, against our target of 5. The database is in Ireland, and each process keeps to 4 connections

- `backend/`: the claims, policies, customers and handlers on Supabase, or in SQLite without it, with the API to read them, to look up the policy wording and the claims manual by section, to work out a payout with our payout rules, and to start, decide, pay and sign off a claim. It also keeps the record of each dispatch and each evaluation, with its claims and what each one took, and scores an evaluation against the handlers' own decisions. A judge, the model Jev on OpenRouter, grades each explanation in an evaluation against the handler's reason. A payout over the approval limit, $1,000 unless a handler changes it, can't be paid until a handler signs off. It keeps the improver's rounds, with what each one proposed, tried, scored and cost, and it applies our rule that keeps a new version or rolls it back. It checks the signed-in handler on every action a handler takes
- `agent/`: the UnderCover Agent, in two parts. The dispatcher, which has no model, works every claim left in progress and then every waiting one, oldest first, with up to 25 claim agents at once. A handler starts one from the queue page. It works an evaluation the same way, over copies of the claims in one of our two labelled sets. The copies never show in the queue. A claim agent works one claim from a clean start: it reads the claim, looks up the sections it needs, works out the payout with our rules, decides the claim and reports each step. It is a LangGraph graph that saves its progress on Supabase after every step. It pays an approval straight after the decision, or pauses when the claim needs a sign-off. The agent's service, a small web service of its own, runs one dispatch or evaluation at a time, and picks a claim back up as soon as a handler signs it off, and pays it. A claim that hits a rate limit or a timeout waits and carries on, and stays in progress for the next dispatch if the model is still too busy. A claim that fails is tried once more, and one that fails twice is left for a handler. It works with the current version of its configuration: its instructions, model and reasoning effort. Version 1's instructions are in `backend/instructions/`. Each claim's work is traced in Langfuse, and its time, tokens and model cost are recorded on our database. A second agent, the improver, works rounds that make the claim agent better. It follows a recipe: read the results, propose a change, have it evaluated, and improve the recipe. Each proposal waits for a handler, and a round that waits survives a restart
- `dashboard/`: the sign-in page; the queue, with a form to start a dispatch, and the latest one's claims, cost, time and summary; a page for each claim, with its evidence, the decision, the agent's steps as they happen and the sign-off; the Scoreboard, with a form to start an evaluation and every evaluation's scores, with a warning when some of its claims weren't worked, each opening to its claims with the agent's decision beside the handler's and the judge's grade; the Improvement page, where a handler starts a round, follows it, approves or rejects what the improver proposes and stops it, with how each version scored, every round and every version of the recipe; the Configuration page, with every version of the claim agent's configuration, its held-out scores and what it changed; and the Settings page, which a handler who can sign off payouts over the limit can change, with the choice of a light or a dark look
- `e2e/`: tests of the whole app, which run beside it on their own ports and database

## Running it

| Command | What it does |
|---|---|
| `npm run dev` | Starts the backend, the agent's service and the dashboard, at http://localhost:5173 |
| `uv run -m agent CLM-1001` | Works one claim: a waiting one, one left partway or one left for a handler |
| `npm run seed` | Resets the queue on Supabase to 25 waiting claims, and clears the agent's saved progress |
| `npm run check` | Runs every check |

To work the whole queue, start a dispatch on the queue page. Stopping the agent's service stops a dispatch at once, and the next one carries on with the claims it left. Ctrl-C stops the command the same way, and naming the claim again carries on.

The agent needs the backend running, and `OPENROUTER_API_KEY` and `DATABASE_URL` in `.env`. It uses `openai/gpt-6-luna`, or the model in `MODEL_NAME`, such as `openrouter/free`. With `MODEL_NAME` set, the judge isn't called and claims show as not graded. With Langfuse's keys in `.env`, each claim is a session in Langfuse, named after the claim and its thread, and so is each of the improver's rounds. Claims are tagged with their run, such as `run-3`, and with their round if they have one, such as `round-1`.

A round works up to 150 claims, so don't run one on a free model. It stops at the spending limit on the Settings page. Start one on the Improvement page, which asks before it starts, approves, rejects or stops anything.

Handlers sign in with their email address, such as `dana.whitfield@undercover.example`, and the password in `HANDLER_PASSWORD`. Only Dana Whitfield can sign off payouts over the limit.

`npm run dev` needs a `.env` file with `OPENROUTER_API_KEY`, `DATABASE_URL`, `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY`, and uses the Supabase database in its `DATABASE_URL`. Our tables are in the schema `undercover`, made the first time the backend starts. Without `DATABASE_URL`, the database is the SQLite file `undercover.db` at the repo root, which `uv run -m backend.seed` resets. The tests always use SQLite files of their own. The API is described at http://127.0.0.1:8000/docs.

The backend finds the agent's service at the address in `UNDERCOVER_AGENT`, or at http://127.0.0.1:8002, and the judge at the one in `UNDERCOVER_JUDGE`, or at https://openrouter.ai.
