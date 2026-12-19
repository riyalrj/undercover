# Plan: approvals that wait, and work that survives a restart

This plan builds what `docs/DURABLE.md` asks for. UnderCover's payout rules become part of the backend, every claim is traced in Langfuse, our records move to Supabase, and the claim agent saves its progress after every step. It can then wait for a handler's sign-off, pay the claim afterwards and carry on after a crash.

It builds on the product as it stands after `docs/PLAN_HARNESS.md`. The Rules in `docs/SPEC.md` stay as they are.

> **SIDENOTE from the brief:** For consistency with the course, please read `labs/week2day3.ipynb` and build the solution in the same style as the lab. Where the lab and this brief differ, follow the brief.

## How it fits together

```
  uv run -m agent                         handler signs off
        |                                        |
        v                                        v
   queue agent                  dashboard --> backend --> records --+
        |                                        |                  |
        | one claim at a time          "CLM-1003 is signed off"     |   Supabase,
        v                                        v                  +-- schema
   claim agent (a graph) <------------- agent's service             |   "undercover"
        |                                                           |
        +--> saves its progress after every step -------------------+
        +--> traces its work to Langfuse
```

The backend stays the only way to read or change a claim. The agent's saved progress goes straight to the database, through LangGraph's checkpointer.

### The claim agent's graph

```
START --> agent <--> tools
            |          |
            |          +-- over the limit --> approval --> pay --> END
            |          +-- approved -------------------->  pay --> END
            |          +-- declined or referred ---------------->  END
            |
            +-- stops without a decision ----------------------->  END (counts as a failure)
```

The node names, the state, the edge functions, `interrupt()`, `Command(resume=...)` and `durability="sync"` follow the lab. Four things differ, because the brief or our product needs them:

| The lab | This build | Why |
|---|---|---|
| A `decide` node turns the reply into a decision | The agent records its decision with a tool, as today | The backend can refuse a decision, and the model has to see why |
| The graph compares the payout with the limit | The backend says whether a claim needs sign-off | The brief: the graph never applies the limit itself |
| The claim id is the thread id | Each try gets a new thread id, saved on the claim | A claim that fails starts afresh, without the failed conversation |
| The `lab` schema | The `undercover` schema | The brief |

### Where a claim stands

There is no new status. "In progress" gets a clearer meaning: the agent still has something to do on the claim.

| Status | Meaning | What moves it on |
|---|---|---|
| Waiting | In the queue | The agent starts it |
| In progress | The agent is deciding it, **or it still has to be paid** | The decision, the payment or a failure |
| Waiting for sign-off | Approved for more than $1,000 | A handler signs off, and it goes **back to in progress** |
| Decided | Declined, referred, or approved **and paid** | Nothing |
| Left for a handler | The agent failed on it twice | Someone runs the agent on that claim by name |

### The API

| Operation | Route | Change |
|---|---|---|
| `work_out_payout` | `POST /api/claims/{claim_id}/payout` | New. Applies our payout rules to the covered lines of a claim |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | The same decision again returns the claim. An approval stays in progress until it is paid |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | The same payment again returns the claim. Paying it makes it decided |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | Records who and when, and tells the agent. It no longer pays |
| `fail_claim` | `POST /api/claims/{claim_id}/failure` | Refuses a claim that has a decision |
| `resume_claim` | `POST /claims/{claim_id}/resume`, on the agent's service | New. Picks up a claim that was signed off |

## What I tested before planning

I ran these in throwaway scripts outside the project, with a stub model. On Supabase I used temporary tables, which are already gone.

| Question | Result | What the plan does |
|---|---|---|
| Does a claim stopped partway carry on? | Yes, from its last saved step. Earlier steps didn't run again | Carries on with the same thread |
| What if it's stopped just after sending a decision? | The next run sends exactly the same decision again | The backend treats a repeat as done |
| What if the model records two decisions in one turn? | The graph crashes with the lab's kind of state | The state allows for it, with a test |
| Does LangGraph's own retry setting cover a slow model? | No. It skips timeouts | Our own rule for what to try again |
| Can a claim pause inside a queue run? | Yes. The queue agent gets its line and goes on | Nothing special is needed |
| Does Ctrl-C stop a run on Windows? | Not until the current claim is finished: 7.2 seconds with an 8 second claim | One setting, which stopped it at once |
| Does the session pooler keep the `undercover` schema setting? | Yes | Set on each connection |
| Can one SQLAlchemy query serve both databases? | Yes, including the customer's name inside the JSON | Each query is written once |
| How fast is Supabase from here? | **180 ms for each query**, about half a second to save a step and 1.4 seconds to connect | Connections stay open, with few queries in each request |
| Who uses the connections? | Supabase's own `pg_net` holds one as `postgres`, so it counts towards the 12 | At most 4 for the backend, and 2 each for the service and a run. That makes 9 with `pg_net` |

Reading the code showed one more thing. **`agent/main.py` loads `.env` as soon as it is imported, so every test run already has your `DATABASE_URL`.** Each test also rebuilds the database it uses. Once the backend reads `DATABASE_URL`, running the tests would wipe the records on Supabase. Phase 1 fixes this before anything connects to it.

## Choices to review

1. **"In progress" covers an unpaid approval.** The brief asks for this after a sign-off. Using it for small approvals too means the next run finds all unfinished work in one place. On the dashboard, a small approval shows as in progress for about a second longer.
2. **The decision ends the model's work.** The graph pays, so the model isn't asked to pay or to write a closing sentence. That saves two model calls on each claim, and a payment no longer depends on the model.
3. **A repeat is the same decision with the same payout.** The reason first recorded is kept. Any other decision on a decided claim is refused, as today.
4. **One function works a claim, wherever it stands.** It starts a waiting claim, carries on with a stopped one and picks up one that was signed off. The run, the named claim and the service all use it, so there is one path to test.
5. **The agent's service does nothing when it starts.** `npm run dev` restarts it whenever its code changes, possibly during a run. Unfinished claims are picked up by the next run, as the brief says.
6. **Claims carried on from an earlier run don't count towards `--max-claims`.** The cap is for claims taken from the queue.
7. **A stopped run is closed by the next one.** Code writes its summary, saying that it was stopped and what became of its claim. The new run then works the rest of the queue with its own to-do list.
8. **Ctrl-C stops the agent at once,** like a crash. This is safe because progress is already saved.
9. **`npm run seed` resets Supabase.** It also clears the agent's saved progress, which would otherwise build up in the free plan's space. `uv run -m backend.seed` still resets the local SQLite file, `undercover.db`, which the app no longer uses once `DATABASE_URL` is set.
10. **The payout tool advises.** The instructions tell the agent to record the payout the tool gives. The backend doesn't check that it did, because the brief doesn't ask for that.

## Phase 1: The payout rules and tracing

**Builds:** the payout operation, the agent's tool for it, tracing in Langfuse, and tests that can't see `.env`.

- `backend/payout.py` holds the rules from `labs/week2day1_payout.py`. The plan's limits and the add-ons come from our records, and the approval limit from our settings, which are loaded from `data/company.json`.
- The operation has no optional inputs, so the quantity, nights, hours and the amount paid by others are always given. The agent's tool describes each one, as the lab does.
- `backend/instructions/claim.md` tells the agent to work out every payout with the tool. The agent still judges what is covered and what counts as one item.
- Each claim's work goes in a Langfuse session named after the claim and its thread. Without Langfuse keys there is no tracing.
- `.env` is loaded only when the agent is started as a program. The tests also clear `DATABASE_URL`, the Langfuse keys and the service's address, in case they are set in the terminal.

**Why first:** the brief asks for it. The fix for `.env` also has to come before the database.

**Success criteria**

- [x] Tests of the manual's three worked examples give $215, $1,500 and $1,150, and only the last two need sign-off
- [x] For 1,000 made-up claims, the backend gives the same calculation and payout as the lab's function
- [x] With the approval limit changed in the settings, the operation's answer changes with it
- [x] The test of the API rules also checks the inputs inside each line, and finds no optional ones
- [x] With a stub, the agent works out a payout, the claim's steps show the calculation, and a line the backend refuses goes back to the model
- [x] A test confirms that importing the agent adds nothing to the environment
- [x] A claim worked with scripted replies appears in Langfuse, read through its API, as one session named after the claim and its thread. With no keys, nothing is sent
- [x] `npm run check:python` passes

## Phase 2: Our records on Supabase

**Builds:** the same tables and queries in SQLAlchemy Core, on SQLite for the tests and on Supabase for the app.

- `backend/database.py` describes the tables once and chooses the database: Supabase when `DATABASE_URL` is in the environment, otherwise SQLite. SQLAlchemy becomes one of the main dependencies.
- On Supabase, a change to a claim locks that claim until it is saved, so the rule and the write it protects stay together. SQLite already lets in one writer at a time.
- Reads don't open a transaction, which would cost two more trips to the database each time.
- `npm run dev` passes `.env` to the backend, `npm run seed` resets Supabase, and an empty database is filled when the backend starts, as now.

**Why now:** saved progress and the records have to be in the same database, and everything after this builds on it.

**Success criteria**

- [x] The backend's tests pass on SQLite with the rules they check unchanged
- [x] Tests show that SQLite is used without `DATABASE_URL`, and that with it the connection uses the `undercover` schema and at most 4 connections
- [x] `npm run seed` reports 25 waiting claims and works while the backend is running. Through the Supabase MCP server, the claims are in `undercover` and nothing is in `public`
- [x] With `npm run dev`, the queue and a claim page load from Supabase
- [x] Eight payments sent at once to a backend on Supabase record one payment. SQLite can't show this, so it is checked on the real database
- [x] The tables can't be read through Supabase's public web API with its publishable key
- [x] Running the tests with `DATABASE_URL` set in the terminal leaves Supabase unchanged
- [x] `npm run check:python` passes

## Phase 3: The claim agent as a graph

**Builds:** the graph in place of `create_agent`, saved progress, the pause for sign-off, and a backend that accepts repeats.

- `agent/graph.py`: the state, the nodes `agent`, `tools`, `approval` and `pay`, the edges and the checkpointer.
- The nodes do what the middleware did: they record every step, return refusals to the model, try a failed model call again and stop after 30 model calls. The calls are counted from the saved conversation, so a restart doesn't reset the count. Today's limit of 40 steps allows about 20.
- The agent loses `pay_claim`, and its instructions change to match. The code that pays an approval left unpaid goes too, because the graph always pays.
- The backend's rules for repeats, and for how long a claim stays in progress.
- The tests use LangGraph's in-memory checkpointer.

Until phase 4, a sign-off still pays the claim itself, as today.

**Why this way:** the model makes the judgment, and code does everything that has to happen exactly once.

**Success criteria**

With stub models, as tests:

- [x] A $420 approval is paid straight after the decision, with no model call in between, and its steps are in order
- [x] A $2,240 approval pauses. The claim waits for sign-off with no payment, and its saved thread is waiting at `approval`
- [x] A declined or referred claim ends without a payment
- [x] A refused decision goes back to the model, which corrects it
- [x] Two decisions in one turn record one
- [x] A model that goes around in circles is stopped after 30 calls, and the claim counts as failed once
- [x] A model call that times out twice and then works doesn't fail the claim. A rejected key isn't tried again
- [x] A claim that fails with an error is started afresh, with a new thread and none of the earlier messages
- [x] The same decision again returns the claim, and a different one is refused. The same payment again returns the claim with its first payment time, and a different amount is refused
- [x] Eight payments at once record one, and all eight are told it is paid
- [x] A claim with a decision can't be failed

And:

- [x] After a claim is worked with scripted replies, its checkpoints are in the `undercover` schema, seen through the Supabase MCP server
- [x] `npm run check:python` passes

## Phase 4: A sign-off picks the claim back up

**Builds:** the agent's service, the call from the backend, and the dashboard's part.

- `sign_off_claim` saves the sign-off and puts the claim back in progress. The backend then answers the dashboard, and calls the agent's service after that. If the service can't be reached, it logs that and the sign-off stands.
- `agent/service.py`: one operation, which answers at once and works in the background. It reads who signed off from the backend, so a call to the service can't make up an approval.
- `npm run dev` starts the service on port 8002 beside the backend and the dashboard.
- The button says "Sign off $2,240.00", because signing off no longer pays. Until the payment arrives, the claim page says that the claim is signed off and the agent pays it next.
- In the end-to-end tests, a small stand-in for the service listens on port 8003 and notes which claims it was asked to pick up.

**Success criteria**

As tests:

- [x] A sign-off records the handler and the time, and the claim is in progress with no payment
- [x] The service is called once, after the sign-off is saved. A refused sign-off calls nobody
- [x] With the service unreachable, the sign-off succeeds and is kept
- [x] From the sign-off to the payment, through the real backend and service with a stub model: the claim is paid once, and the model isn't called again
- [x] Asking the service twice pays once. Asking for a claim that nobody has signed off pays nothing
- [x] Component tests cover a claim that is signed off and not yet paid
- [x] An end-to-end test signs off in the browser, sees the stand-in receive that claim, and sees the page go from in progress to paid

And in the running app on Supabase, with scripted replies and the Playwright MCP server:

- [x] A claim signed off on the dashboard shows as paid within five seconds, with the handler and the time. I'll report the times I measure
- [x] Screenshots of the claim page before, during and after, in light and dark, follow `docs/BRAND.md`, and the console has no errors
- [x] `npm run e2e` passes while `npm run dev` is running, and nothing reaches the service on port 8002
- [x] `npm run check` passes

## Phase 5: Carrying on after a stop

**Builds:** runs that first finish what was left undone.

- Before anything else, a run carries on with every claim in progress: stopped partway, approved and not yet paid, or signed off while the agent was away. `uv run -m agent CLM-1001` does this for that claim only.
- It closes a run that was stopped, as in choice 7.
- Ctrl-C stops the agent at once.

This replaces today's rule that a claim left in progress counts as a failure.

**Success criteria**

With stub models, as tests:

- [x] A claim stopped after its first steps carries on with the same thread. It doesn't read the claim again, its attempts are unchanged, and it has one decision
- [x] A claim stopped before its first step was saved starts from the beginning with the same thread
- [x] A claim stopped between its decision and its payment is paid once by the next run
- [x] A claim signed off while the agent was away is paid by the next run, before that run takes a new claim
- [x] If the payment itself fails, the claim stays in progress, the line about it says so, and the next run pays it
- [x] Naming a claim leaves other unfinished claims alone
- [x] A stopped run is closed with a summary that says so. The new run's cap isn't used up by the claims it carried on
- [x] When the only work left is an unfinished claim, the command finishes it and then says no claims are waiting

And on Supabase, with scripted replies:

- [x] A run killed after a claim's first steps carries on with the same thread the next time, with the attempts unchanged and one decision
- [x] Ctrl-C stops a run within a second, and the next run carries on in the same way
- [x] `npm run check:python` passes

## Phase 6: Everything together

**Builds:** the documents, then a live trial of the whole product.

**Success criteria**

- [x] `npm run check` passes with `.env` moved out of the way. I put it back straight after
- [x] On Supabase, with scripted replies, a run capped at five claims works five. One waits for a sign-off, is signed off on the dashboard and is paid
- [x] During that run, Supabase shows no more than 12 connections for `postgres`, through the Supabase MCP server
- [x] Through Langfuse's API, the held claim's session has traces from before and after the sign-off
- [x] `docs/SPEC.md` (its section on working the queue), `docs/TECH_STACK.md`, `docs/PROCESS.md` and `docs/STATUS.md` describe the product as it now is. The spec's Rules are unchanged
- [x] On the free model, after `npm run seed`, `uv run -m agent --max-claims 3` is killed during its first claim and started again. The first claim carries on, then the new run works three more
- [ ] On the default model, after `npm run seed`, `uv run -m agent --max-claims 5` works five claims, and one over the limit is signed off and paid. **This needs credit on the OpenRouter account**, so it stays unticked until there is some

At the end I reset the queue, so you start with 25 waiting claims.

## The free model

Almost everything here can be proved without OpenRouter. Scripted replies stand in for the model, and the rest is real: Supabase, Langfuse, the agent's service and the dashboard. Only the last two checks in phase 6 need a real model.

The trial on the free model needs roughly 35 to 40 of the day's 50 requests. There is one risk. Your OpenRouter account shows $0 of credit and $0.19 used, so it is slightly below zero, and OpenRouter may refuse even free models while it is. I'll send one small request first. If it is refused, I'll leave that check unticked and tell you.

## Before we start

**Your Supabase project is in Ireland, and that is the one decision I need from you.** From this computer, a connection takes 194 ms to Ireland and 61 ms to Mumbai. I estimate that a signed-off claim would show as paid in 4 to 7 seconds from Ireland and 2 to 4 from Mumbai, and the brief asks for five. Every claim the agent works would also be several seconds quicker.

Moving is easiest now, while the project is empty:

1. In Supabase, create a new project in the Mumbai region (ap-south-1), with a password of letters and numbers. The free plan allows two active projects, so the Ireland one can stay until this one works.
2. Copy its session pooler connection string, as in the lab, and replace `DATABASE_URL` in `.env`.
3. Run `claude mcp remove supabase`, then the command from the lab's MCP cell for the new project, and sign in with `/mcp`.

If you'd rather stay in Ireland, the plan still works. The page would check for the payment every second after a sign-off, and the five seconds might still be missed at times.

Nothing needs moving from `undercover.db`. All 25 of its claims are waiting and it has no steps or runs.

## Known limits

- **One run at a time.** Two runs at once would both carry on with the same claim. It would still be decided and paid once, but work would be wasted.
- **A step can be listed twice.** If the agent stops after recording a step and before saving its progress, that step runs again and shows twice on the claim page. A model call cut off partway is made again too.
- **Langfuse holds what the agent reads,** including the stories and medical documents. Section 11 of the claims manual says not to copy customer data outside the claims platform. The data here is made up. With real customers, UnderCover would have to agree to this first, hide those details in the traces or host Langfuse itself.
- **A trace can lose its last few seconds** when the agent is stopped abruptly. The claim's own steps are saved separately.
- **Supabase pauses a free project** after a week without use. It can be restored from Supabase's site.

## Not in this plan

- Rejecting a held payout, which the brief leaves for later.
- Tracing the queue agent. The brief asks for each claim's work.
- Comparing the agent's decisions with the handlers'. `data/evals/` stays closed.
- The README on your GitHub page, and pushing this branch. I can do both after the build if you want.
