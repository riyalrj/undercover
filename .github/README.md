# UnderCover: an AI agent for travel insurance claims

My build of the claims pilot from Ed Donner's course, "AI FDE: The Forward Deployed Engineer & Agentic AI Architect".

UnderCover is a fictional travel insurer. An AI agent works its queue of claims: it reads each claim, the customer's policy and the policy wording, then approves, declines or refers the claim and explains why. Handlers follow its work on a dashboard and sign off large payouts.

![The claims queue, with where each claim stands](images/queue.png)

![A claim approved for $2,240, waiting for a handler to sign off](images/claim.png)

_The claims are fictional. In these screenshots a script plays the agent's part, as in the end-to-end tests._

## How it works

```
dashboard (React) --+
                    +--> backend (FastAPI) <--> SQLite
agent (LangChain) --+
        |
        +--> OpenRouter
```

- **The backend owns the rules.** A payout over $1,000 can't be paid until a handler signs off, even if the agent tries. Each claim gets one decision and one payment.
- **The agent's tools cover one claim only.** A run can't read, decide or pay any other claim.
- **The model sees less personal data.** Customers' contact details and dates of birth are left out of their records.
- **Every step is recorded**, so handlers can watch the agent work.

The design choices are in [docs/PLAN.md](../docs/PLAN.md).

## Running it

You need [uv](https://docs.astral.sh/uv/) and Node 24 or 26.

```
git clone https://github.com/riyalrj/undercover.git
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
| `uv run -m agent` | Works every waiting claim |
| `uv run -m backend.seed` | Resets the queue |
| `npm run check` | Runs every check |

## Status

- The pilot is built and `npm run check` passes: 54 Python tests, 15 dashboard tests and 4 end-to-end tests.
- With free models, the agent has worked 8 of the 25 claims, up to OpenRouter's daily limit: 6 were paid and 2 waited for sign-off. The full queue hasn't been run yet, and I haven't measured the accuracy of its decisions.
- Next: the agent's harness, so that one run plans and works the whole queue and recovers from failures.

## Credits

The spec, data, labs, guides and project skeleton are from [Ed Donner's course repo](https://github.com/ed-donner/undercover), and his README is [here](../README.md). I built the backend, agent, dashboard and tests with Claude Code as my coding agent.
