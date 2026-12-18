# UnderCover: an AI agent for travel insurance claims

My build of the claims platform from Ed Donner's course, "AI FDE: The Forward Deployed Engineer & Agentic AI Architect".

UnderCover is a fictional travel insurer. An AI agent plans a run through its queue of claims as a to-do list, then works them one at a time. For each claim it reads the evidence, looks up the rules, approves, declines or refers the claim, and explains why. Handlers follow its work on a dashboard and sign off large payouts.

![The queue page, with the agent's to-do list, its summary and where each claim stands](images/queue.png)

![A claim approved for $3,750, waiting for a handler to sign off](images/claim.png)

_The claims are fictional. In these screenshots the agent's code ran with scripted replies in place of a model._

## How it works

```
dashboard (React) --+
                    +--> backend (FastAPI) <--> SQLite
agent (LangChain) --+
        |
        +--> OpenRouter
```

- **The backend owns the rules.** A payout over $1,000 can't be paid until a handler signs off, even if the agent tries. Each claim gets one decision and one payment.
- **Two agents share the work.** A queue agent plans the run and hands over each claim to a claim agent, which starts fresh and can reach only that claim.
- **Rules are looked up by section.** The claim agent reads the parts it needs of the policy wording and the claims manual, and the claim page shows which ones.
- **Failures don't stop a run.** A claim that fails goes back in the queue for one more try, then is left for a handler. Code checks for missed claims before a run finishes.
- **The model sees less personal data.** Customers' contact details and dates of birth are left out of their records.
- **Every step is recorded**, so handlers can watch the agent work.

The design choices are in [docs/PLAN.md](../docs/PLAN.md) for the pilot and [docs/PLAN_HARNESS.md](../docs/PLAN_HARNESS.md) for the agent's harness.

## Running it

You need [uv](https://docs.astral.sh/uv/) and Node 24 or 26.

```
git clone -b week1day5-rj https://github.com/riyalrj/undercover.git
cd undercover
uv sync
npm install
npm run dev
```

The dashboard is at http://localhost:5173 and needs no API key.

To run the agent, add a `.env` file with your [OpenRouter](https://openrouter.ai) key. The second line picks free models:

```
OPENROUTER_API_KEY=your-key
MODEL_NAME=openrouter/free
```

Then, with the app running, use a second terminal:

| Command | What it does |
|---|---|
| `uv run -m agent CLM-1001` | Works one claim |
| `uv run -m agent --max-claims 5` | Works up to five claims |
| `uv run -m agent` | Works every waiting claim |
| `uv run -m backend.seed` | Resets the queue |
| `npm run check` | Runs every check |

## Status

- The pilot and the agent's harness are built, and `npm run check` passes: 104 Python tests, 21 dashboard tests and 6 end-to-end tests.
- The pilot's agent worked 8 of the 25 claims on free models, up to OpenRouter's daily limit. The harness has been tested with scripted replies and hasn't decided a claim with a real model yet. I haven't measured the accuracy of its decisions.
- Next: durable state, with Supabase and LangGraph.

## Credits

The spec, data, labs, guides and project skeleton are from [Ed Donner's course repo](https://github.com/ed-donner/undercover), and his README is [here](../README.md). I built the backend, agent, dashboard and tests with Claude Code as my coding agent.
