# Plan: a swarm of claim agents and a scoreboard

This plan builds what `docs/SWARM.md` asks for. A dispatcher with no model takes over from the queue agent and works up to 25 claims at once. Handlers start it from the dashboard. Every claim's cost and time is recorded, and a new Scoreboard page shows how often the agent agrees with the handlers.

It builds on the product as it stands after `docs/PLAN_DURABLE.md`. The Rules in `docs/SPEC.md` stay as they are.

> **SIDENOTE from the brief:** For consistency with the course, please read `labs/week2day4.ipynb` and build the dispatcher in the same style as the lab. Where the lab and this brief differ, follow the brief.

## How it fits together

```
  queue page: start a dispatch, N = 3        Scoreboard page: start an evaluation
              |                                          |
              +----------------> backend <---------------+
                                   |  "start, with N"         answers at once, or
                                   v                          409 if one is running
                            agent's service
                                   |
                                   v
              dispatcher (a graph with no model): list_claims
                     |             |             |
                     v             v             v        up to N at once
                work_claim    work_claim    work_claim
                     |             |             |
                     v             v             v
                claim agent   claim agent   claim agent   one thread for each claim
                     |             |             |
                     +--> backend: steps, decision, payment, cost and time
                     +--> its own saved progress on Supabase
                     +--> its own Langfuse session, tagged with the run
```

The dispatcher only starts claims and keeps count. The claim agent works each one as it does today, with its saved progress, its pause for a sign-off and its recovery after a restart.

### The dispatcher's graph

```
START --> list_claims --> one Send for each claim --> work_claim --> END
                                                        |
                                                        +-- a rate limit or a timeout: wait, then carry on
                                                        +-- still there after the waits: error_handler,
                                                            which leaves the claim in progress
```

The state, the `Send`s, `max_concurrency`, the `RetryPolicy` and the names `list_claims`, `fan_out` and `work_claim` follow the lab. These things differ:

| The lab | This build | Why |
|---|---|---|
| The whole swarm is one graph on one thread | Each claim keeps its own thread, outside the dispatcher's graph | The brief: a claim can wait days for a sign-off |
| A retry works the claim again from the start | A retry carries on from the last saved step | The brief: the same attempt |
| Any error is tried again | Only rate limits and timeouts are | The brief |
| When the retries run out, the run stops | The claim stays in progress and the run goes on | The brief |
| Results are collected in the graph's state | They are read from the records | The totals are still right after a crash |
| Langfuse gets one trace for the swarm | It gets one trace for each claim, with the run's tag | The brief |

### What we record

| Table | Holds | |
|---|---|---|
| `runs` | Each dispatch or evaluation: its set, N, model, reasoning effort, start and finish, and whether it was stopped | Replaces today's runs and their to-do lists |
| `run_claims` | The claims in each run, in order | New |
| `work` | Each stretch of work on a claim: its run if it has one, seconds, tokens and cost | New |
| `held_out_claims` | The held-out claims, out of the queue | New |
| `answers` | The handlers' decisions on both sets, and which claims are `tiny` | New. No claim operation reads it |
| `claims` | As today, plus the evaluation a copy belongs to and the claim it copies | Two columns added |

### The API

| Operation | Route | Change |
|---|---|---|
| `start_dispatch` | `POST /api/dispatches` | New. Asks the service to start one, with N |
| `get_latest_dispatch` | `GET /api/dispatches/latest` | Replaces `get_latest_run`. Its claims, cost, time and summary |
| `start_evaluation` | `POST /api/evaluations` | New. Asks the service to start one, with N and the set |
| `list_evaluations` | `GET /api/evaluations` | New. The scoreboard, newest first |
| `get_evaluation` | `GET /api/evaluations/{run_id}` | New. Its claims, with both decisions |
| `record_dispatch`, `record_evaluation` | `POST /api/runs/dispatches`, `POST /api/runs/evaluations` | New. The service creates the run, and for an evaluation the copies |
| `list_run_claims` | `GET /api/runs/{run_id}/claims` | New. What the dispatcher has to work |
| `finish_run` | `POST /api/runs/{run_id}/finish` | No longer takes a summary |
| `stop_runs` | `POST /api/runs/stop` | New. Marks unfinished runs as stopped |
| `record_work` | `POST /api/claims/{claim_id}/work` | New. Seconds, tokens and cost |
| `add_steps` | `POST /api/claims/{claim_id}/steps` | Replaces `add_step`. Takes several steps at once |
| `get_instructions` | `GET /api/instructions` | Returns the claim agent's instructions only |
| `start_run`, `write_todos` | | Gone |

The agent's service gains `start_dispatch` (`POST /dispatches`) and `start_evaluation` (`POST /evaluations`) beside `resume_claim`.

## What I tested before planning

I ran these in throwaway scripts outside the project, with no model. The checks on Supabase used temporary tables or `SELECT 1`, so they left nothing behind.

| Question | Result | What the plan does |
|---|---|---|
| Does `max_concurrency` really allow 25 at once? | Yes. 40 one-second tasks ran 25 at a time, and never more than 3 with N=3 | Uses it as the brief says |
| Does a retried claim carry on from its last saved step? | Yes. Its earlier steps didn't run again | Nothing special is needed |
| Does the `error_handler` keep the dispatch going? | **Only partly.** It runs, and every claim is worked. Then LangGraph 1.2.12 raises the same error again as the graph closes. The cause is in its `_executor.py`, and 1.3.5 fixes it | Catches that one error at the end (choice 1) |
| How long does saving a step take? | 3 trips to the database of 190 ms each | Fewer trips (phase 1) |
| What happens with 25 claims on 4 connections? | See below | Fewer trips, longer waits before giving up |
| What does a new HTTP client cost? | 34 ms. The agent makes one for every request, which adds up to 8 seconds for 25 claims | One client for the process |

### Where the time would go with 25 at once

I replayed a typical claim's trips to Supabase, with a 3 second sleep in place of each of 4 model calls:

| | Trips for each claim | Time for a claim at N=3 | Time for a claim at N=25 | 25 claims at N=25 |
|---|---|---|---|---|
| The code as it is | 111 | 34 s | 78 s | 81 s |
| With the steps sent together | 64 | 25 s | 47 s | 49 s |

The claims end up queueing for the backend's 4 connections. Sending the steps together saves a lot, but claims at N=25 would still be slower than at N=3, because the database is in Ireland. With the 61 ms trips I measured to Mumbai, a model of the same work gives 16 and 17 seconds. See "Before we start".

## Choices to review

1. **Catch LangGraph's repeated error, and keep its version.** Upgrading to 1.3.5 would also move `langchain-core` from 1.6 to 1.9 for every lab in the course. One `except` at the end of a dispatch does the job, and does no harm after an upgrade.
2. **One set of waits.** Today a step of the claim agent's graph waits after rate limits and timeouts. If the dispatcher's waits were added on top, a slow model could hold a claim for over half an hour. So rate limits and timeouts go to the dispatcher alone, with waits of 4, 8, 16, 32 and 64 seconds. Other passing errors from the model are still tried again inside the graph, as today.
3. **`uv run -m agent CLM-1001` uses the dispatcher's worker too,** so one claim gets the same waits. Its work is recorded with no run.
4. **A failed claim is tried again straight away.** The same worker does it, so it doesn't wait for the slowest claim in the dispatch.
5. **Claims left in progress go first,** then the waiting ones, each oldest submitted first.
6. **The summary is worked out when the page asks for it.** Nothing is stored that could go out of date, so once a handler signs off a payout, it drops off the list of those waiting.
7. **The clock runs while a claim agent is at work on the claim.** It leaves out the wait for a sign-off and the dispatcher's waits after a rate limit. The time for the whole run includes everything.
8. **Time is recorded with each model call,** and once more at the end. A dispatch that is killed loses only the seconds since the last call.
9. **A copy is named after its claim and its evaluation,** such as CLM-1001-E4. The agent isn't told that a claim is a copy, so it works it like any other. Its `read_claim` tool leaves that one field out.
10. **Only a finished evaluation shows its measures.** One that is running or was stopped shows how far it got. Claims it never reached would otherwise count as needless referrals.
11. **Each claim has a lock in the agent's service.** A dispatch skips a claim that is being paid after a sign-off, and a sign-off waits the second or two a claim agent may need to put the claim down.

## Phase 1: The model, the cost and the time

**Builds:** GPT-6 Luna as the default, a record of every claim's cost and time, and fewer trips to the database.

- The default becomes `openai/gpt-6-luna` with low reasoning effort. `MODEL_NAME` still chooses another, which runs with none set.
- The graph's `agent` node reads the tokens and `usage.cost` from each reply and records them through `record_work`, with the seconds since the last record.
- `add_steps` takes all the steps of one reply together. Reading a policy or a customer takes fewer queries. The agent keeps one HTTP client.

**Why first:** the brief asks for it. Every later phase runs through this code, so the trips should come down before 25 claims at once depend on them.

**Success criteria**

- [x] With no `MODEL_NAME`, the model is `openai/gpt-6-luna` with low reasoning effort. With one, that model is used with none
- [x] With a stub whose replies carry a cost, the claim's record has the tokens and cost of each call, and its total is their sum. A reply with no cost counts as $0
- [x] A claim that fails and is tried again keeps the cost and time of both tries
- [x] A claim that waits for a sign-off doesn't count the wait. The test uses a clock it controls
- [x] A claim killed partway keeps the cost and time up to its last model call
- [x] The claim page shows the same steps as before, in the same order
- [x] On Supabase with scripted replies, I count the trips for one claim and report them. The replay above expects about 64, down from 111. Measured: 62, down from 97 for the same claim on the earlier code
- [x] `npm run check:python` passes

## Phase 2: The dispatcher in place of the queue agent

**Builds:** `agent/dispatcher.py`, its runs in the backend, and the claims of a dispatch in the run panel. The queue agent goes.

- `work(claim_id, run_id)` in `agent/main.py` is the one function the dispatcher calls. It carries on a claim in progress or starts a waiting one, lets a rate limit or a timeout through, and settles the claim after any other error.
- Each claim run gets a `PostgresSaver` of its own on the shared pool. It takes a connection for each save, where today it holds one until the claim is done.
- Each process uses at most 4 connections. Requests wait up to a minute for one, where the agent gives up after 10 seconds today.
- Gone: `agent/queue.py` and its middleware, `backend/instructions/queue.md`, the to-do list with its tool, column and end-to-end test, and `uv run -m agent` without a claim id. The instructions page shows the claim agent's instructions.

**Why this way:** choosing the next claim is a fixed rule, so code does it, at no cost and with nothing to check afterwards.

**Success criteria**

With stub models, as tests:

- [x] With N=3, never more than 3 claims are worked at once, and three are. With N=1, they are worked in order: in progress first, then oldest submitted first
- [x] A claim that hits a rate limit, then a timeout, carries on with the same thread. It has one decision, no failures, and its earlier steps appear once
- [x] A claim that is still hitting a limit after its waits stays in progress. The other claims are all worked and the dispatch finishes. The next dispatch decides that claim on the same thread
- [x] A claim that fails once is tried again in the same dispatch and decided. One that fails twice is left for a handler, and the others are worked
- [x] A claim stopped partway by a crash is carried on by the next dispatch with one decision and no failure
- [x] A claim over the limit waits for its sign-off without holding up the dispatch
- [x] Two claims worked at once never mix their steps, their cost or their Langfuse sessions, and each trace carries its run's tag
- [x] A claim that is already being picked up after a sign-off is skipped
- [x] `uv run -m agent CLM-1001` works one claim, with the same waits, and records its work with no run. Without a claim id, the command says what it needs
- [x] `git grep -nE "write_todos|queue\.md|max.claims" -- backend agent dashboard e2e` finds nothing
- [x] `npm run check` passes

## Phase 3: Starting a dispatch from the dashboard

**Builds:** the form on the queue page, the service's part, and the finished run panel.

- **The form:** the number of claim agents at once, from 1 to 25 and starting at 3, and a button to start the dispatch.
- **The service** answers at once or refuses with a 409. It then creates the dispatch through the backend and works in the background. When it starts up, it marks any run still open as stopped before it takes a new one.
- **The run panel:** each claim with its status and a link, the model cost and the time. Then the summary: how many were approved, declined and referred, the payouts waiting for a sign-off, and the claims left for a handler or still in progress.
- **The end-to-end stand-in** for the service becomes a small server of its own on port 8003, because two test files now need it.

**Success criteria**

As tests:

- [x] Starting a dispatch passes N to the service. 0 and 26 are refused
- [x] A second start is refused while a dispatch is running, with a sentence that the page shows. So is a dispatch during an evaluation, and an evaluation during a dispatch
- [x] With the service unreachable, the start says that the agent's service isn't running
- [x] A dispatch left open by a service that died shows as stopped once the service starts again
- [x] The summary is right for a dispatch with a claim in each state, worked out from the records alone. After a sign-off, that payout is no longer listed as waiting
- [x] The dispatch's cost and time include a failed try, and leave out work done on the same claim outside the dispatch
- [x] Component tests cover the form, a dispatch that is running, finished and stopped, and a refused start
- [x] An end-to-end test starts a dispatch in the browser and sees the stand-in receive N. It then plays the claims through the API, and the panel follows them to the summary

And in the running app on Supabase, with scripted replies:

- [x] A dispatch started in the browser works all 25 claims, and the panel keeps up with no refresh
- [x] Screenshots of the queue page in light and dark, and on a narrow screen, follow `docs/BRAND.md`, and the console has no errors
- [x] `npm run check` passes

## Phase 4: Evaluations

**Builds:** the labelled sets in the database, copies of their claims, and the scoring.

- Seeding loads the held-out claims and the handlers' decisions into their own tables.
- `record_evaluation` copies the claims of a set, whole or just its five `tiny` ones. Each copy gets a new id, also in its record. The queue and the dispatches leave copies out.
- The dispatcher works the copies as it works a dispatch. An approval held for sign-off counts as finished. The copy's saved progress is cleared once it is settled, and a stopped evaluation's is cleared when the service next starts.
- `backend/scores.py` works out the measures with the lab's definitions. A claim with no decision counts as a referral.

I open `data/evals/` in this phase, as the brief allows, and only so that code can load it. I won't read the handlers' reasons or change the agent's instructions, because the held-out set is only a fair test if nobody has tuned to it.

**Success criteria**

With stub models, as tests:

- [x] After an evaluation, the queue, its statuses and the latest dispatch are exactly as before
- [x] An evaluation of the tiny held-out claims works the right five, and the original claims have no steps
- [x] A copy approved for more than $1,000 counts as finished. Signing it off is refused, and its saved progress is gone, like every other copy's
- [x] `get_claim` on a copy, and everything else the agent can read about it, holds nothing from the handlers' decisions. What the agent's tools return gives no sign that it is a copy, apart from its id
- [x] Every measure matches one I worked out by hand, for a made-up evaluation with a right approval, a wrong amount, a wrongful decline, a wrongful approval, a needless referral and a claim with no decision
- [x] For 1,000 made-up results, the measures match the lab's own functions. I checked this once, against the notebook's own cells, so that the tests don't depend on the notebook
- [x] An evaluation records its set, N, model and reasoning effort, and for each claim the decision, payout, reason, cost and time
- [x] An evaluation that is stopped shows as stopped, and the next dispatch doesn't touch its copies
- [x] `npm run check:python` passes

## Phase 5: The Scoreboard page

**Builds:** the scoreboard, the page for one evaluation, and the page of a copy.

- **The scoreboard:** a form for the set, whole or tiny, and N. Below it are the evaluations, newest first, with every measure and the settings they ran with.
- **One evaluation:** its claims, with the agent's decision and payout beside the handler's, the cost and the time. A miss is marked in Raspberry and in words, and each claim links to its page.
- **A copy's page** says which claim and evaluation it belongs to, and has no sign-off form.

**Success criteria**

- [x] Component tests cover an empty scoreboard, an evaluation that is running, finished and stopped, the form and a refused start
- [x] Component tests cover an evaluation with hits and misses, and the page of a copy whose approval is over the limit
- [x] An end-to-end test starts an evaluation in the browser and sees the stand-in receive N and the set. It then plays the evaluation through the API, and the scoreboard shows its measures
- [x] Screenshots of the scoreboard, an evaluation and a copy, in light and dark and on a narrow screen, follow `docs/BRAND.md`, and the console has no errors
- [x] `npm run check` passes

## Phase 6: Everything together

**Builds:** the documents, then live checks of the whole product.

- `docs/SPEC.md` (its sections on working the queue and on what the team needs to see), `docs/TECH_STACK.md`, `docs/PROCESS.md` and `docs/STATUS.md` describe the product as it then is. The spec's Rules don't change.
- The brief asks for changes to rules 10 and 13 of `docs/CODE_STANDARDS.md`. Ours has six rules, so I'll add two short ones for the same purpose: the agent's five parts, and what happens when a claim's work fails.

**Success criteria**

- [x] `npm run check` passes with `.env` moved out of the way. I put it back straight after
- [x] The documents match the product

On Supabase with Langfuse, after `npm run seed`, with scripted replies that take as long as a real model:

- [x] A dispatch at N=3 is stopped partway by killing every process on port 8002, and `npm run dev` stops with it. After a restart the dispatch shows as stopped
- [x] A dispatch at N=25 carries on the claims left in progress as the same attempts, and the start times of the rest show 25 at work at once. It takes well under the sum of its claims' times. The three claims left in progress carried on with the same threads and no failures. By then only 16 claims were left, and all 16 started within five seconds. The run took 48 seconds, against 429 for its claims added up. The evaluation at N=25 had all 25 at work at once
- [x] No claim fails for want of a connection, and the Supabase MCP server shows no more than 12 connections for `postgres` during the dispatch. It showed 9 each time, with up to 23 claims in progress
- [x] I report the time for a claim at N=3 and at N=25, and where any difference comes from. The median was 21 seconds at N=3, 30 with 16 at work and 36 to 39 with 25. The difference is the wait for one of the 4 connections that each process has: 15 seconds for each claim with 25 at work, and almost nothing at N=3
- [ ] A sign-off is paid within five seconds, and I report the times. Today it takes 3.6 to 4.9 seconds with nothing else running. **Not met with 25 claims at work:** it took 3.2 seconds with nothing else running, 4.9 with 16 claims at work and 7.1 with 25. The sign-off waits for the same connections as the claims do
- [x] An evaluation of the evaluation set at N=25 and one of the tiny held-out claims at N=5 appear on the scoreboard, and the queue's counts don't change
- [x] Through Langfuse's API, the N=25 dispatch's claims are found together by its tag

On the free model, after another `npm run seed`:

- [ ] An evaluation of the five tiny held-out claims at N=3 finishes and shows on the scoreboard with every measure. **Partly done:** it finished with every measure, but the day's free requests ran out after 15 replies, so the agent decided one claim of the five. It waited and left the others, as it should. Start it again on a day with its 50 requests unused. It needs no reseed

On the default model. **These need credit on the OpenRouter account**, so they stay unticked until there is some:

- [ ] The two dispatches above, with GPT-6 Luna
- [ ] The two evaluations above, with GPT-6 Luna

At the end you have 25 waiting claims, and one evaluation from a real model on the scoreboard. The scripted ones are cleared by the second seed, because their scores mean nothing.

## The free model

Everything except the last three criteria can be proved without OpenRouter. The replies are scripted, and the rest is real: Supabase, Langfuse, the service and the dashboard.

`openrouter/free` allows 20 requests a minute and 50 a day. I estimate 30 to 40 requests for the five tiny claims, so the trial uses most of one day. I chose N=3 because the lab's free version does. At the brief's N=5, it would run into the 20 a minute more often.

A whole dispatch of 25 claims doesn't fit in a day on the free model. Once the day's requests run out, each claim the dispatch reaches waits about two minutes and stays in progress. The next day's dispatch carries on with them.

## Before we start

**One decision is yours, and the build can start without it: where the database is.** Your Supabase project is in Ireland, 190 ms away for each trip.

- **Stay in Ireland.** Everything works. At N=25 each claim takes roughly twice as long as at N=3, and a sign-off during a large dispatch will probably miss the five seconds.
- **Move to Mumbai,** 61 ms away. By my model, claims would take about as long at N=25 as at N=3, and a sign-off should be paid within five seconds at any time. It takes a new free project in ap-south-1, its session pooler address in `DATABASE_URL`, and the Supabase MCP server pointed at it. `npm run seed` fills it.

On the free model you won't run 25 at once, so staying costs you little in practice.

**The tables change, so phase 1 needs one `npm run seed`.** It drops the old runs and their to-do lists. All 25 claims are waiting today, so nothing else is lost.

## Known limits

- **An account with no credit fails every claim.** OpenRouter's refusal isn't a rate limit, so on the default model each claim would fail twice and be left for a handler. Keep `MODEL_NAME=openrouter/free` in your `.env`. If it happens, `npm run seed` puts the queue back.
- **Editing the agent's code stops a dispatch,** because `npm run dev` restarts the service when a file in `agent/` changes. The next dispatch carries on.
- **The command runs apart from the service.** If you name a claim that a dispatch is already working, both work it. It would still be decided and paid once.
- **Accuracy varies between runs,** so one evaluation is a sample. With 25 claims, each one is worth four points.

## Not in this plan

- Changing the agent's instructions because of its scores. That is the next brief's subject.
- Sending the scores to Langfuse, as the lab does. The brief puts them on our scoreboard.
- The README on your GitHub page, and pushing this branch. I can do both after the build if you want.
