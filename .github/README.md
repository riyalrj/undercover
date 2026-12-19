# UnderCover: an AI agent for travel insurance claims

My build of the claims platform from Ed Donner's course, "AI FDE: The Forward Deployed Engineer & Agentic AI Architect".

UnderCover is a fictional travel insurer. A swarm of AI agents works through its queue of claims, up to 25 at once. For each claim, an agent reads the evidence, looks up the rules, works out the payout, approves, declines or refers the claim, and explains why. Handlers follow the work on a dashboard and sign off large payouts, which the agent then pays. A scoreboard compares the agent's decisions with the handlers' own.

![The queue page during a dispatch, with five claims in progress at once](images/queue.png)

![A claim approved for $3,750, waiting for a handler to sign off](images/claim.png)

_The claims are fictional. In these screenshots the agent's code ran with scripted replies in place of a model._

## How it works

```
dashboard (React) ---> backend (FastAPI) <---> Supabase (Postgres)
                         ^        |                 ^
                         |        | start, sign-off | saved progress
                         |        v                 |
                       agent (LangGraph) -----------+
                         |
                         +--> OpenRouter (models), Langfuse (traces)
```

- **The backend owns the rules.** It works out payouts with UnderCover's payout rules. A payout over $1,000 can't be paid until a handler signs off, even if the agent tries. Each claim gets one decision and one payment.
- **The agent waits for people.** When a payout needs a sign-off, the agent saves its place and stops. A sign-off on the dashboard wakes it up, and it pays the claim. That took 3 to 5 seconds in my tests, and 7 with 25 claims at work.
- **Stopped work carries on.** Progress is saved after every step, so if a dispatch is killed, the next one picks its claims up from there.
- **Many claims at once.** A dispatcher, plain code with no model, gives each claim an agent of its own, which starts fresh and can reach only that claim.
- **Failures don't stop a dispatch.** A claim that hits a rate limit waits and carries on. One that fails gets one more try, then is left for a handler.
- **The agent is scored.** An evaluation works copies of claims that handlers have already decided. The scoreboard shows its accuracy, the cost of its mistakes, and the model cost and time for a claim. The agent never sees the handlers' answers.
- **The model sees less personal data.** Customers' contact details and dates of birth are left out of their records.
- **Every step is recorded** on the claim's page, and traced in Langfuse.

The design choices are in the plans for [the pilot](../docs/PLAN.md), [the agent's harness](../docs/PLAN_HARNESS.md), [the durable state](../docs/PLAN_DURABLE.md) and [the swarm](../docs/PLAN_SWARM.md).

## Running it

You need [uv](https://docs.astral.sh/uv/), Node 24 or 26, an [OpenRouter](https://openrouter.ai) key and a free [Supabase](https://supabase.com) project.

```
git clone -b week2day4-rj https://github.com/riyalrj/undercover.git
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

Run `npm run dev`, and the dashboard is at http://localhost:5173. Start a dispatch on the queue page, or an evaluation on the scoreboard. These run in a second terminal:

| Command | What it does |
|---|---|
| `uv run -m agent CLM-1001` | Works one claim |
| `npm run seed` | Resets the queue, and clears the scoreboard |
| `npm run check` | Runs every check |

## Status

- The pilot, the agent's harness, the durable state and the swarm are built, and `npm run check` passes: 201 Python tests, 33 dashboard tests and 7 end-to-end tests.
- With scripted replies on Supabase, I killed a dispatch partway. The next one finished its three claims and worked 13 more, all at once, in 48 seconds. One after another, they would have taken about 5 minutes.
- I haven't measured the agent's accuracy yet. My first evaluation on free models ran out of free requests after one claim of five, and the default model, `openai/gpt-6-luna`, hasn't been tried.
- Next: versions of the agent's configuration, and an agent that improves them.

## Credits

The spec, data, labs, guides and project skeleton are from [Ed Donner's course repo](https://github.com/ed-donner/undercover), and his README is [here](../README.md). I built the backend, agent, dashboard and tests with Claude Code as my coding agent.
