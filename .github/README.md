# UnderCover: an AI agent for travel insurance claims

My build of the claims platform from Ed Donner's course, "AI FDE: The Forward Deployed Engineer & Agentic AI Architect".

UnderCover is a fictional travel insurer. An AI agent plans a run through its queue of claims as a to-do list, then works them one at a time. For each claim it reads the evidence, looks up the rules, works out the payout, approves, declines or refers the claim, and explains why. Handlers follow its work on a dashboard and sign off large payouts, which the agent then pays.

![The queue page, with the agent's to-do list, its summary and where each claim stands](images/queue.png)

![A claim approved for $3,750, waiting for a handler to sign off](images/claim.png)

_The claims are fictional. In these screenshots the agent's code ran with scripted replies in place of a model._

## How it works

```
dashboard (React) ---> backend (FastAPI) <---> Supabase (Postgres)
                         ^        |                 ^
                         |        | sign-off        | saved progress
                         |        v                 |
                       agent (LangGraph) -----------+
                         |
                         +--> OpenRouter (models), Langfuse (traces)
```

- **The backend owns the rules.** It works out payouts with UnderCover's payout rules. A payout over $1,000 can't be paid until a handler signs off, even if the agent tries. Each claim gets one decision and one payment.
- **The agent waits for people.** When a payout needs a sign-off, the agent saves its place and stops. A sign-off on the dashboard wakes it up, and it pays the claim. That took 3.6 to 4.9 seconds in my tests.
- **Stopped work carries on.** Progress is saved after every step, so if a run is killed, the next one picks the claim up from there.
- **Two agents share the work.** A queue agent plans the run and hands over each claim to a claim agent, which starts fresh and can reach only that claim.
- **Failures don't stop a run.** A claim that fails goes back in the queue for one more try, then is left for a handler. Code checks for missed claims before a run finishes.
- **The model sees less personal data.** Customers' contact details and dates of birth are left out of their records.
- **Every step is recorded** on the claim's page, and traced in Langfuse.

The design choices are in the plans for [the pilot](../docs/PLAN.md), [the agent's harness](../docs/PLAN_HARNESS.md) and [the durable state](../docs/PLAN_DURABLE.md).

## Running it

You need [uv](https://docs.astral.sh/uv/), Node 24 or 26, an [OpenRouter](https://openrouter.ai) key and a free [Supabase](https://supabase.com) project.

```
git clone -b week2day3-rj https://github.com/riyalrj/undercover.git
cd undercover
uv sync
npm install
```

Add a `.env` file. `DATABASE_URL` is Supabase's session pooler connection string, and `MODEL_NAME` here picks free models:

```
OPENROUTER_API_KEY=your-key
MODEL_NAME=openrouter/free
DATABASE_URL=your-connection-string
```

To trace the agent's work in [Langfuse](https://langfuse.com), add `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` too.

Run `npm run dev`, and the dashboard is at http://localhost:5173. Then use a second terminal:

| Command | What it does |
|---|---|
| `uv run -m agent CLM-1001` | Works one claim |
| `uv run -m agent --max-claims 5` | Finishes any claim left partway, then works up to five more |
| `uv run -m agent` | The same, for every waiting claim |
| `npm run seed` | Resets the queue |
| `npm run check` | Runs every check |

## Status

- The pilot, the agent's harness and the durable state are built, and `npm run check` passes: 151 Python tests, 21 dashboard tests and 6 end-to-end tests.
- On free models, I killed a run during its first claim. The next run finished that claim and worked three more. The default model, `deepseek/deepseek-v4.1-flash`, hasn't been tried yet, and I haven't measured the accuracy of the agent's decisions.
- Next: a swarm of claim agents, and evaluations.

## Credits

The spec, data, labs, guides and project skeleton are from [Ed Donner's course repo](https://github.com/ed-donner/undercover), and his README is [here](../README.md). I built the backend, agent, dashboard and tests with Claude Code as my coding agent.
