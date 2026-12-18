# Plan: the agent's harness

This plan builds what `docs/HARNESS.md` asks for. The agent runs the whole queue itself, keeps a to-do list the team can watch, hands each claim to a fresh helper, looks up the claims manual, and recovers when something fails.

It builds on the pilot as it stands. The rules in `docs/SPEC.md` stay, including sign-off on payouts over $1,000.

## How it fits together

```
uv run -m agent --max-claims 5
        |
   queue agent ---- to-do list, summary ----> backend ----> queue page
        |
        |  work_claim("CLM-1003")      one at a time, a fresh start for each
        v
   claim agent ---- steps, decision, payment ----> backend ----> claim page
        |
        +---- reads the claim, the policy, the history,
              and sections of the manual and the wording
```

Both are made with LangChain's `create_agent`, as now. The claim agent is the pilot's agent with new tools and instructions. The queue agent is new, and to it a claim agent is one tool call that returns one line.

### Where a claim stands

One status is new, and a failed claim can now go back to waiting.

| Status | Meaning | What moves it on |
|---|---|---|
| Waiting | In the queue, new or after one failure | The agent starts it |
| In progress | The agent is working on it | A decision, or a failure |
| Waiting for sign-off | Approved for more than $1,000 | A handler signs off |
| Decided | Declined, referred, approved for $1,000 or less, or signed off | Nothing |
| **Left for a handler** | The agent failed on it twice | Someone runs the agent on that claim by name |

### The API

| Operation | Route | Change |
|---|---|---|
| `get_section` | `GET /api/documents/{document}/sections/{number}` | New. One section of the manual or the wording |
| `fail_claim` | `POST /api/claims/{claim_id}/failure` | New. Records a failure with its reason |
| `start_run` | `POST /api/runs` | New. Starts a run with its cap |
| `get_latest_run` | `GET /api/runs/latest` | New. The run, its to-do list and its summary |
| `write_todos` | `PUT /api/runs/{run_id}/todos` | New. Replaces the to-do list |
| `finish_run` | `POST /api/runs/{run_id}/finish` | New. Records the summary |
| `get_instructions` | `GET /api/instructions` | Returns two sets: running the queue and working a claim |
| `start_claim` | `POST /api/claims/{claim_id}/start` | Keeps earlier steps, and refuses a claim already in progress |

## What I tested before planning

I ran these with a stub model in a throwaway script, outside the project.

| Question | Result | What the plan does |
|---|---|---|
| Can a tool run a second agent inside it? | Yes. When the inner agent crashed, the outer one got a line about it and carried on | `work_claim` is a tool that runs a claim agent |
| If the model asks for two claims at once, do they run side by side? | One after the other, in order, with `max_concurrency` set to 1 | One claim at a time |
| Can code stop the agent finishing too soon? | Yes. Middleware can add a message and send it back to the model | The check for missed claims is code |
| What if the model ignores that message? | It loops. LangChain's call limit didn't stop it when listed before my check, because its counter was skipped | The same reminder is never sent twice. That ended the loop after 2 calls |
| What does LangChain's retry middleware do when it gives up? | By default it turns the error into an ordinary reply, so the failure is hidden | It is set to raise the error, so the claim counts as failed |

## Choices to review

1. **Code guarantees what must not go wrong, and the model does the rest.** The model chooses the order, writes the to-do list, decides claims and writes the summary. Code enforces the cap, catches failures and checks for missed claims, so these hold even when a cheap model is careless.
2. **Our own to-do tool.** LangChain's `TodoListMiddleware` has three statuses, and the brief needs a fourth, left for a handler. It also keeps the list in memory, where the dashboard can't see it. A small `write_todos` tool that saves to the backend covers both.
3. **The agent gets a contents list and reads sections by number.** The list is about 1,100 characters, against 24,000 for both documents. It includes the topics inside each section, because a title such as "7. Interpretation notes" doesn't show that the wild animals rule is there. I chose this over a word search, which fails when the customer's words differ from the manual's. It is also how a handler uses a contents page.
4. **"Left for a handler" is its own status.** Recording a referral instead would put a decision on file that nobody made.
5. **Failures are counted in the database.** The count survives if the computer stops, so a claim that keeps crashing the agent can't be tried forever.
6. **Steps from a failed try are kept.** The pilot cleared them on a restart. A handler who is left a claim needs to see what happened both times, and the brief wants every step recorded.
7. **Code finishes an unpaid approval.** If the model fails after approving a claim for $1,000 or less but before paying it, code pays the approved amount. Without this the claim would be decided and never paid, because a decided claim can't be started again. The backend still refuses a second payment or a different amount.
8. **One set of retries.** The retry middleware tries a failed model call up to four more times over about a minute. I turn off the OpenAI client's own retries, or the two would multiply. The middleware also covers a case the client misses: OpenRouter can send an error inside a reply marked as successful.
9. **A named claim skips the queue agent.** `uv run -m agent CLM-1001` goes straight to the claim agent, with the same handling of failures. It needs no to-do list, and it saves model calls.
10. **The queue agent doesn't see customers' names.** It gets the claim id, type, summary, filing date, amount and earlier failures, which is enough to plan the order.

## Phase 1: Looking things up

**Builds:** the manual and the wording by section, the claim agent's new tools and instructions, and the new default model.

- `backend/documents.py` splits `data/claims_manual.md` and `data/policy_wording.md` into sections, and makes the contents list.
- `backend/instructions/claim.md` replaces `backend/instructions.md`. It follows section 4 of the manual, "Working a claim", says which sections to read for every claim and which to read when something comes up, and ends with the contents list. I write it from the wording and the manual, and `data/evals/` stays closed.
- `read_wording` and `read_manual` each take a list of section numbers, so several sections cost one model call. The step on the claim page names them, such as "Read the claims manual: 9. Repeat claims".
- The default model becomes `deepseek/deepseek-v4.1-flash` with low reasoning effort. `MODEL_NAME` still overrides it.
- `docs/SPEC.md` takes the manual out of "Not for now", and `docs/TECH_STACK.md` names the new model.

**Why first:** it changes how a claim is decided, and it can be checked on one claim before a whole run depends on it.

**Success criteria**

- [x] `GET /api/documents/claims_manual/sections/9` returns all of "9. Repeat claims" and nothing from section 10
- [x] A test reads all 12 sections of the wording and 14 of the manual, and nothing from either document's sections is lost
- [x] Asking for section 99 returns 404 with a sentence the agent can act on, and a stub that does this carries on
- [x] The claim instructions list all 26 sections with their topics, including "Wild animals", and don't contain the sections' text
- [x] With a stub, reading two sections in one call adds steps that name both
- [x] The default model is `deepseek/deepseek-v4.1-flash` with low reasoning effort, and `MODEL_NAME` overrides it
- [ ] With a real model, one claim whose story involves a wild animal shows the manual's section 7 among its steps. Not done yet: the day's 50 free requests were already used when I tried it with CLM-1020
- [x] `npm run check:python` passes

## Phase 2: A claim that fails

**Builds:** what happens when a claim goes wrong, in the backend and around the claim agent.

- `fail_claim` takes a claim in progress, adds a step with the reason and counts the failure. The first failure puts the claim back in the queue and the second leaves it for a handler. A decided claim is refused, so a late error can't undo a decision.
- `work`, in `agent/main.py`, runs one claim and always settles it. A timeout, a provider error, a crash, too many turns or ending without a decision all count as a failure. It returns one line: the decision and payout, or what went wrong.
- Retries on model calls, as in choice 8, with a two-minute limit on each call.
- An approval left unpaid is paid, as in choice 7.

**Why before the queue agent:** a run can only be trusted to keep going if a single claim can't break it.

**Success criteria**

Each of these is a test:

- [x] A claim that fails once is waiting again, with its failure counted and its steps kept, and it can be started again
- [x] A claim that fails twice is left for a handler, with the steps of both tries
- [x] A decided claim can't be failed, restarted or decided again, and a claim in progress can't be started a second time
- [x] A model call that times out twice and then works doesn't fail the claim
- [x] A model that keeps failing, one that goes around in circles and one that stops without deciding each count as one failure, and none leaves the claim in progress
- [x] A model that fails after approving $420 leaves the claim decided with one payment of $420. After approving $2,240 it leaves the claim waiting for sign-off with no payment
- [x] `uv run -m agent CLM-1001` works one claim, says what went wrong if it fails, and can be run again, including on a claim left for a handler

And:

- [x] `npm run check:python` passes

## Phase 3: The queue agent

**Builds:** the run, its to-do list, and the agent that works the queue.

- A `runs` table with the cap, the to-do list, the summary and the start and finish times.
- `backend/instructions/queue.md`: how to plan the list, choose an order, hand over claims, deal with a failed one and write the summary. It suggests oldest first and leaves the order to the agent.
- `agent/queue.py`: the queue agent with three tools. `read_queue` lists the waiting claims, `write_todos` saves the list, and `work_claim` hands over one claim and returns its one line.
- The cap counts different claims, so trying a failed claim again doesn't use up another place. `work_claim` refuses any claim beyond the cap and any claim that isn't waiting.
- `uv run -m agent` works the whole queue and `uv run -m agent --max-claims 5` caps it. Each prints a line as a claim finishes, then the summary.

**Why this way:** the queue agent only ever sees one line for each claim, so its conversation stays short however long the run is, and each claim agent starts with a clean one.

**Success criteria**

With stub models, as tests:

- [x] A run over three claims writes its to-do list, works each claim and saves its summary. `GET /api/runs/latest` returns the list with its statuses and the summary
- [x] With a cap of 2, a stub that asks for a third claim is refused, and 23 claims are still waiting
- [x] A claim that fails doesn't stop the run, and the claims after it are worked
- [x] A failed claim goes back in the queue and is tried again in the same run, without using up the cap
- [x] A claim that fails twice is left for a handler, and the run carries on
- [x] The queue agent's messages hold none of a claim's story, documents or customer name, and each claim agent starts with none of another claim's messages
- [x] Two claims asked for in one turn are worked one after the other
- [x] `npm run check:python` passes

## Phase 4: Checking before it finishes

**Builds:** the check for missed claims, and recovery from a run that died.

- Middleware on the queue agent looks at the backend whenever the model tries to finish. If a waiting claim within the cap was missed, or a to-do item is still open, it tells the model which ones and sends it back to work. It never sends the same reminder twice.
- A new run first deals with any claim left in progress by a run that died, for example when the computer was switched off. This counts as a failure, like any other. Running a claim by name does the same for that claim only.
- If the queue agent itself can't go on, for example because the provider is down, the run is closed with the reason as its summary, and the claims not yet worked stay waiting.

**Why code:** the brief asks for this check every time, and an instruction alone can be skipped.

**Success criteria**

With stub models, as tests:

- [x] A stub that finishes after two of three claims is told which one it missed, works it and then finishes
- [x] With a cap of 2 and both claims worked, the other 23 aren't reported as missed
- [x] A claim that failed once and wasn't tried again is reported as missed
- [x] A stub that finishes with an open to-do item is asked to update its list
- [x] A stub that ignores the reminder doesn't loop, and the run still finishes
- [x] A claim left in progress by a dead run is back in the queue when the next run starts, and is left for a handler if that was its second failure. Running that claim by name works it
- [x] When the queue agent's model keeps failing, the run is closed with the reason and no claim is in progress
- [x] `npm run check:python` passes

## Phase 5: The dashboard

**Builds:** the to-do list on the queue page, the new status, and the two sets of instructions.

- **The run:** a panel above the queue with the to-do list, how many items are done, the cap, and the summary when the run ends. It updates every two seconds like the rest of the page, and shows the latest run until a new one starts.
- **To-do items:** to do is Marigold, in progress is Cerulean, done is Sea Green and left for a handler is Raspberry, always with the status in words.
- **The queue and the claim page:** "Left for a handler" in Raspberry, which `docs/BRAND.md` keeps for alerts. The claim page says that the agent failed twice and shows the last reason.
- **Instructions:** one part for running the queue and one for working a claim, both read only.

**Why now:** phases 3 and 4 settle what a run looks like, so the page can be built against real ones.

**Success criteria**

- [x] Component tests cover the to-do list in each status, a finished run with its summary, no run yet, a claim left for a handler, and both sets of instructions
- [x] In the browser with Playwright MCP, changing the list through the API updates the open page within a few seconds, with no refresh
- [x] A claim's steps name the sections the agent read, and opening a step shows the text it got
- [x] Screenshots of the queue, a claim and the instructions, in light and dark and on a narrow screen, follow `docs/BRAND.md`
- [x] The browser console has no errors
- [x] `npm run check:ts` passes

## Phase 6: End to end, and a trial run

**Builds:** the end-to-end tests and the documents, then a run with a real model.

- The end-to-end tests play the agent's part through the API, as now, so they never call a model.
- `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is.

**Success criteria**

- [x] An end-to-end test follows a run: the list appears, items are ticked off, and the summary shows at the end
- [x] An end-to-end test follows a claim that fails twice and shows as left for a handler
- [x] `npm run check` passes
- [x] The three documents match the product: the statuses, the commands, the model, the manual and the two agents
- [ ] On a free model, after a reset, `uv run -m agent --max-claims 3` works three claims on its own. The dashboard shows the list being ticked off and the sections each claim agent read, and 22 claims stay waiting. Not done yet: the day's 50 free requests were already used
- [ ] On the default model, after a reset, `uv run -m agent --max-claims 5` does the same with five claims, and 20 stay waiting. **This needs credit on the OpenRouter account**, so it stays unticked until there is some

At the end I reset the queue, so you start with 25 waiting claims.

## The free model

Building and testing use stub models and no OpenRouter requests. Only two checks call a real model: one claim in phase 1 and three in phase 6.

An account without credit gets 50 free requests a day. The pilot used those up on 8 claims, about 6 for each. Looking up sections adds one or two, and the queue agent needs roughly 8 of its own for a short run. I estimate 30 to 35 requests for three claims. Five would come close to the whole day's 50, so I capped the free trial at three.

`MODEL_NAME=openrouter/free` stays in your `.env`. To try the default model later, take that line out.

## Before we start

The database needs a new column in phase 2 and a new table in phase 3, so each of them resets it with `uv run -m backend.seed`. Nothing is lost today: all 25 claims are waiting and there are no steps on file.

## Known limits

- **One run at a time.** A second run started alongside the first would treat the claim in progress as left behind. No claim could be decided or paid twice, because the backend refuses that, but work would be wasted.
- **A provider that refuses everything costs one try.** If the daily limit is reached partway through a claim, that claim fails once, then the queue agent can't reach the model either and the run stops. The claims not yet worked aren't touched.
- **The to-do list and the summary are the agent's own account.** The table of claims below them is the record.
- **If the computer stops between an approval and its payment,** the claim shows "Not paid yet" and nothing pays it later. The gap is one model call.
- **Following the manual isn't measured here.** The claim page shows what the agent read. Whether its decisions match the handlers' isn't checked in this plan.

## Not in this plan

- Comparing the agent's decisions with the handlers'. `data/evals/` stays closed.
- Working several claims at once, starting a run from the dashboard, and a screen for handlers to decide the claims left for them.
- The README on your GitHub page. It describes the pilot, so it will need an update after this build if you want one.
