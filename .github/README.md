# UnderCover: an AI agent for travel insurance claims

My build of the claims platform from Ed Donner's course, "AI FDE: The Forward Deployed Engineer & Agentic AI Architect".

UnderCover is a fictional travel insurer. A swarm of AI agents works through its queue of claims, up to 25 at once. For each claim, an agent reads the evidence, looks up the rules, works out the payout, approves, declines or refers the claim, and explains why. Handlers follow the work on a dashboard and sign off large payouts, which the agent then pays. A scoreboard compares the agent's decisions with the handlers' own, and a second agent proposes better versions of the first.

![The queue page during a dispatch, with five claims in progress at once](images/queue.png)

![A claim approved for $3,750, waiting for a handler to sign off](images/claim.png)

![The improver's proposed change to the agent's instructions, waiting for a handler to approve it](images/improvement.png)

_The claims are fictional. In these screenshots a script played the agents' part, so the decisions, costs and proposals aren't a model's._

## How it works

```
dashboard (React) ---> backend (FastAPI) <---> Supabase (Postgres)
                         ^        |                 ^
                         |        | start, approve  | saved progress
                         |        v                 |
                      agents (LangGraph) -----------+
                         |
                         +--> OpenRouter (models), Langfuse (traces)
```

- **The backend owns the rules.** It works out payouts with UnderCover's payout rules. A payout over the approval limit, $1,000 to start with, can't be paid until a handler signs off, even if the agent tries. Each claim gets one decision and one payment.
- **Handlers sign in** with Supabase Auth, and the backend checks who they are on every action. Only one of the three can sign off large payouts or change the settings.
- **The agent waits for people.** When a payout needs a sign-off, the agent saves its place and stops. A sign-off on the dashboard wakes it up, and it pays the claim. That took 3 to 5 seconds in my tests, and 7 with 25 claims at work.
- **Stopped work carries on.** Progress is saved after every step, so if a dispatch is killed, the next one picks its claims up from there.
- **Many claims at once.** A dispatcher, plain code with no model, gives each claim an agent of its own, which starts fresh and can reach only that claim.
- **Failures don't stop a dispatch.** A claim that hits a rate limit waits and carries on. One that fails gets one more try, then is left for a handler.
- **The agent is scored.** An evaluation works copies of claims that handlers have already decided. The scoreboard shows its accuracy, the cost of its mistakes, and the model cost and time for a claim. A judge, another model, grades each explanation against the handler's reason. The claim agent never sees the handlers' answers.
- **A second agent improves the first.** The improver reads the scores and proposes a change to the claim agent's instructions, model or reasoning effort. A handler approves or rejects it. The new version is then tested on claims the improver never sees. It's kept if it meets the objectives, at least one score clearly improves and none gets much worse. Otherwise it's rolled back. Each round has a spending limit.
- **The model sees less personal data.** Customers' contact details and dates of birth are left out of their records.
- **Every step is recorded** on the claim's page, and traced in Langfuse.

The design choices are in the plans for [the pilot](../docs/PLAN.md), [the agent's harness](../docs/PLAN_HARNESS.md), [the durable state](../docs/PLAN_DURABLE.md), [the swarm](../docs/PLAN_SWARM.md) and [the improver](../docs/PLAN_IMPROVE.md).

## Running it

You need [uv](https://docs.astral.sh/uv/), Node 24 or 26, an [OpenRouter](https://openrouter.ai) key and a free [Supabase](https://supabase.com) project.

```
git clone -b week2day5-rj https://github.com/riyalrj/undercover.git
cd undercover
uv sync
npm install
```

In Supabase, under **Authentication**, add the three handlers in `data/handlers.json` as users with one password, and turn off new sign-ups.

Add a `.env` file. `DATABASE_URL` is Supabase's session pooler connection string, and `MODEL_NAME` here picks free models:

```
OPENROUTER_API_KEY=your-key
MODEL_NAME=openrouter/free
DATABASE_URL=your-connection-string
VITE_SUPABASE_URL=your-project-url
VITE_SUPABASE_PUBLISHABLE_KEY=your-publishable-key
```

To trace the agent's work in [Langfuse](https://langfuse.com), add `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` too.

Run `npm run dev`, and sign in at http://localhost:5173 as `dana.whitfield@undercover.example`. Start a dispatch on the queue page, an evaluation on the scoreboard, or a round on the Improvement page. A round works up to 150 claims, so it needs a paid model: remove `MODEL_NAME` to use the default. These run in a second terminal:

| Command | What it does |
|---|---|
| `uv run -m agent CLM-1001` | Works one claim |
| `npm run seed` | Resets the queue, and clears the scoreboard, the improver's rounds and its versions |
| `npm run check` | Runs every check |

## Status

- The pilot, the agent's harness, the durable state, the swarm and the improver are built, and `npm run check` passes: 424 Python tests, 88 dashboard tests and 13 end-to-end tests.
- With scripted replies on Supabase, I killed a dispatch partway. The next one finished its three claims and worked 13 more, all at once, in 48 seconds. One after another, they would have taken about 5 minutes.
- With scripted replies again, the improver ran two rounds. The change in the first was kept. The change in the second, worse on purpose, was rolled back. I restarted the agent while a proposal was waiting, and the round carried on.
- I haven't measured the agent's accuracy yet, or whether the improver really improves it. My first evaluation on free models ran out of free requests after one claim of five, and the default model, `openai/gpt-6-luna`, hasn't been tried.
- Next: security, then production on AWS.

## Credits

The spec, data, labs, guides and project skeleton are from [Ed Donner's course repo](https://github.com/ed-donner/undercover), and his README is [here](../README.md). I built the backend, agent, dashboard and tests with Claude Code as my coding agent.
