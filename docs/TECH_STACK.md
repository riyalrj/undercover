# Tech stack

- `backend/`: FastAPI and SQLAlchemy Core, on the Supabase Postgres database in `DATABASE_URL`, or SQLite when that isn't set, as in the tests. Each query is written once for both. Our tables, with the agent's saved progress, are in the schema `undercover`. The session pooler allows 15 connections in all, so each process uses at most 4. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: LangChain and LangGraph on OpenRouter. A queue agent, on `create_agent`, runs the queue and hands each claim to a claim agent, a LangGraph graph with one entry point that takes a claim id. Its nodes are `agent`, `tools`, `approval` and `pay`. It waits for a sign-off with `interrupt()`, and saves its progress after every step with LangGraph's Postgres checkpointer and `durability="sync"`. The agent therefore always needs `DATABASE_URL`, and the tests keep its progress in memory. The agent is synchronous, because async Postgres connections don't work with Windows' default event loop. Both reach claims and their instructions only through the backend's API. The claim agent looks up the policy wording and the claims manual by section. Both use `openai/gpt-6-luna` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`, with no reasoning effort set.
- The agent's service, `agent/service.py`: a small FastAPI app on port 8002. The backend calls it after each sign-off, at the address in `UNDERCOVER_AGENT` or `http://127.0.0.1:8002`, and it picks that claim back up.
- Langfuse: each claim's work is traced in one session, named after the claim and its thread. Without Langfuse's keys there is no tracing.
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The keys are in `.env`: `OPENROUTER_API_KEY`, `DATABASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`.
