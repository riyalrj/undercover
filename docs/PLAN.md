# Plan: the claims pilot

This plan builds the pilot in `docs/SPEC.md`: a backend that holds the claims and enforces the rules, the UnderCover Agent, which decides claims from the command line, and a dashboard where the handlers follow its work and sign off large payouts.

The skeleton's `npm run check` passes today on Windows with Node 24.17, which `package.json` allows.

## How it fits together

```
data/*.json --seed--> SQLite <--> backend (FastAPI) <--HTTP-- agent (uv run -m agent) --> OpenRouter
                                       ^
                                       +--HTTP-- dashboard (React)
```

The backend owns every rule. The agent and the dashboard are both clients of its API, so a rule holds whatever the agent tries.

### Where a claim stands

| Status | Meaning | What moves it on |
|---|---|---|
| Waiting | In the queue | The agent starts it |
| In progress | The agent is working on it | The agent records a decision |
| Waiting for sign-off | Approved for more than $1,000 | A handler signs off |
| Decided | Declined, referred, approved for $1,000 or less, or signed off | Nothing |

### The API

| Operation | Route | Used by |
|---|---|---|
| `list_claims` | `GET /api/claims` | both |
| `get_claim` | `GET /api/claims/{claim_id}` | both |
| `get_policy` | `GET /api/claims/{claim_id}/policy` | both |
| `get_customer` | `GET /api/claims/{claim_id}/customer` | both |
| `get_instructions` | `GET /api/instructions` | both |
| `start_claim` | `POST /api/claims/{claim_id}/start` | agent |
| `add_step` | `POST /api/claims/{claim_id}/steps` | agent |
| `decide_claim` | `POST /api/claims/{claim_id}/decision` | agent |
| `pay_claim` | `POST /api/claims/{claim_id}/payment` | agent |
| `list_steps` | `GET /api/claims/{claim_id}/steps` | dashboard |
| `list_handlers` | `GET /api/handlers` | dashboard |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | dashboard |

`GET /api/health` stays as it is.

## Choices to review

1. **Signing off also pays.** When a handler signs off, the backend records the sign-off and the payment together, so no claim is left signed off and unpaid. `pay_claim` stays a separate operation, which the agent calls after it approves a claim for $1,000 or less.
2. **One decision and one payment per claim.** A payment must match the approved payout exactly. The agent can't get past the limit by paying a large claim in parts, paying twice or changing its decision.
3. **The agent's tools take no claim id.** They are made for the claim being worked, so a run can't read, decide or pay another claim.
4. **The policy wording goes in the system prompt.** It is short, every claim needs all of it, and this way the agent can't skip it. The claim, the policy and the claim history are tools, so each shows up as a step.
5. **The agent sees only the personal data it needs.** `get_customer` returns the name, the customer's start date and the claim history. It leaves out the email, phone, address and date of birth, because the agent's prompts go to an outside model.
6. **Python's own `sqlite3`.** The schema is small and needs no ORM. SQLAlchemy is in a dependency group that `uv sync` doesn't install by default.
7. **The dashboard checks for changes every two seconds.** With one agent and a few handlers, that feels live and is much simpler than a socket.
8. **Links use the URL hash, such as `#/claims/CLM-1001`.** Three pages don't need a routing library, and the back button and refresh still work.
9. **The agent calls `127.0.0.1` instead of `localhost`.** I timed both on this Windows computer: 2.2 seconds a call for `localhost` and 0.03 for `127.0.0.1`. At around 20 calls a claim, that saves over 40 seconds on each one.

## Phase 1: The records and the API to read them

**Builds:** the SQLite database, the seed, and every `GET` route except `list_steps` and `get_instructions`.

- `backend/database.py`: the tables and a connection for each request. The file is `undercover.db` at the repo root, which git ignores, or the path in `DATABASE_PATH`.
- `backend/seed.py`: loads the claims, policies, customers, plans, handlers and the $1,000 limit from a named list of files. The backend seeds an empty database when it starts, and `uv run -m backend.seed` resets the queue.
- `backend/models.py`: the request and response models.
- `get_policy` returns the policy with its plan's limits and its add-ons, so neither the agent nor a handler has to look them up.

**Why first:** the agent and the dashboard both depend on it, and it can be checked on its own.

**Success criteria**

- [x] `uv run -m backend.seed` reports 25 waiting claims, and also works while the backend is running
- [x] `GET /api/claims` returns CLM-1001 to CLM-1025 in order, all waiting
- [x] `GET /api/claims/CLM-1001` returns the story, 3 items, 4 documents, $420.00 claimed and no decision
- [x] `GET /api/claims/CLM-1021/policy` returns the Premium plan with a $300 per-item limit and the Electronics Plus add-on with its $1,200 limit
- [x] `GET /api/claims/CLM-1002/customer` returns 2 earlier claims and no contact details or date of birth
- [x] An unknown claim id returns 404
- [x] A test reads the OpenAPI schema and confirms that every operation has an `operation_id`, a one-line description and no optional inputs. It covers the operations added later too
- [x] `git grep -n evals -- backend agent dashboard` finds nothing
- [x] `npm run check:python` passes

## Phase 2: Deciding, paying and signing off

**Builds:** the operations that change a claim, and `list_steps`. The rules are in `backend/claims.py`, and each rule is checked in the same transaction as the write it protects.

- `start_claim` takes the thread id and moves a waiting claim to in progress. It also restarts a claim that is already in progress and clears its steps, so a run that failed halfway can be repeated.
- `decide_claim` takes the reason, the policy section, the decision and the payout. An approval needs a payout above zero, and a decline or a referral needs zero.
- `pay_claim` takes the amount and records the payment. No money moves.
- `sign_off_claim` takes the handler's id and checks `can_approve_over_limit`.
- A refused request returns 409 with a sentence that the agent or a handler can act on.

**Why before the agent:** the $1,000 rule has to hold in the backend before anything can try to break it.

**Success criteria**

Each of these is a test:

- [x] A claim can't be decided before it is started, or decided twice
- [x] An approval for $0 and a decline for $50 are both rejected with 422
- [x] A $420 approval is decided at once and can be paid once. A second payment or a different amount is refused
- [x] A declined or referred claim can't be paid
- [x] An approval for $1,000.00 needs no sign-off, and one for $1,000.01 does
- [x] An approval for $2,240 waits for sign-off. Paying $2,240 or $900 is refused and no payment is recorded
- [x] After a handler signs off, that claim is decided, shows who signed off and when, and has one payment of $2,240
- [x] Signing off is refused for a claim that isn't waiting for it, for an unknown handler and for a handler without the authority
- [x] Two payments sent at the same moment record one payment

And in the running system:

- [x] The $2,240 case gives the same results through the API of a running backend
- [x] `npm run check:python` passes

## Phase 3: The agent

**Builds:** the agent's instructions, its tools and the command line.

- `backend/instructions.md`: what the agent does, how to decide, how to work out a payout and how to explain a decision. `get_instructions` returns it with the full policy wording. It includes no rules from the claims manual, and tells the agent to refer a claim when a required document is missing or the wording doesn't settle it.
- `agent/tools.py`: `read_claim`, `read_policy`, `read_claim_history`, `record_decision` and `pay_claim`. When the backend refuses a request, the tool returns the reason so the agent can respond to it. Any other error stops the run.
- `agent/main.py`: `run(claim_id, thread_id)` starts the claim, gets the instructions, runs `create_agent` and reports each message, tool call and result to `add_step` as it happens. A limit on the number of turns stops a model that goes around in circles.
- `agent/__main__.py`: `uv run -m agent` works every waiting claim in queue order, and `uv run -m agent CLM-1001` works one. Each prints a line with the outcome, including when the agent finished without a decision.

If a run fails, the queue stops with the error. Running `uv run -m agent` again carries on with the waiting claims, and the failed one can be repeated by its id.

**Why this way:** the model decides, and ordinary code starts the claim and reports the steps, so the steps can't be skipped or made up.

**Success criteria**

With a stub model, as tests:

- [x] A full run on one claim reads the records, records a $420 approval and pays it, with its steps stored in order
- [x] A stub that tries to pay a $2,240 approval is refused, receives the reason, and leaves the claim waiting for sign-off with no payment
- [x] The queue command works only the waiting claims, in order, and the single-claim command works only that claim
- [x] A run that ends without a decision is reported as such and can be repeated
- [x] The system prompt is what `get_instructions` returns

With a real model. I checked these with `MODEL_NAME=openrouter/free`, because the OpenRouter account has no credit for the default model:

- [x] `uv run -m agent CLM-1001` records a decision with a reason of two or three sentences and a policy section
- [x] `uv run -m agent CLM-1003`, a claim for $3,800, ends without a payment. If the agent approves more than $1,000, the claim is waiting for sign-off
- [x] `npm run check:python` passes

## Phase 4: The dashboard's queue and instructions

**Builds:** the dashboard's layout, the queue page and the instructions page.

- The brand's fonts, colors and surfaces, in light and dark to match the computer's setting.
- **Queue:** a count for each status, then a table with the claim, customer, type, summary, amount claimed, status, decision and payout. Waiting is Marigold, in progress is Cerulean, waiting for sign-off is Coral and decided is Sea Green, always with the status in words.
- **Instructions:** the agent's instructions and the policy wording, formatted and read only. This adds `react-markdown` and `remark-gfm`, because the wording has a table that is hard to read as plain text.
- A clear message when the backend can't be reached.

This replaces the skeleton's page and its tests, which only show whether the backend is up.

**Why now:** the agent has left real claims and steps in the database, so the pages can be built against them.

**Success criteria**

- [x] Component tests cover the queue, its counts, the instructions and the message when the backend is down
- [x] In the browser with Playwright MCP, the queue shows 25 claims and its counts match `GET /api/claims`
- [x] Starting a claim through the API changes its status in the open page within a few seconds, with no refresh
- [x] The instructions page shows the text from `GET /api/instructions` with the limits as a table, and nothing on it can be edited
- [x] Screenshots in light and dark follow `docs/BRAND.md`: no one-edge borders, no outlines on panels, no gradients and readable text
- [x] The browser console has no errors
- [x] `npm run check:ts` passes

## Phase 5: The claim page

**Builds:** the page for one claim, opened from the queue.

- **The claim:** the story, the items, the documents in full, the policy with its limits and add-ons, and the customer's claim history.
- **The decision:** the decision, the payout, the policy section, the reason and where the payment stands.
- **Sign-off:** shown only while a claim waits for it. A handler picks their name and presses a button that states the amount, such as "Sign off and pay $2,240.00".
- **The agent's steps:** listed as they happen, with the details of each one a click away.

**Why a list of names:** the pilot has no sign-in, so the page has to ask who is signing off.

**Success criteria**

- [x] Component tests cover a claim in each status, each decision, and the sign-off, including a refused one
- [x] With CLM-1002 open in the browser, running `uv run -m agent CLM-1002` adds steps to the page while the agent works, then the decision, with no refresh
- [x] A claim waiting for sign-off shows no payment. After signing off in the browser, it shows the handler's name, the payment and the status Decided, and `GET /api/claims/{claim_id}` agrees
- [x] The sign-off controls are absent from a claim in any other status
- [x] The longest claim, CLM-1016 with its full discharge summary, is readable on a laptop screen and a narrow one
- [x] Screenshots in light and dark follow `docs/BRAND.md`, and the console has no errors
- [x] `npm run check:ts` passes

## Phase 6: End to end, and the whole queue

**Builds:** the end-to-end tests, then runs the real agent on all 25 claims.

- The Playwright tests start their own backend and dashboard on separate ports with their own database. Today they reuse whatever is running on port 8000, so they would change the handlers' queue.
- The tests play the agent's part by calling the API, so they never call a model.

**Why last:** it checks the pieces together, and a full run shows problems that single claims don't.

**Success criteria**

- [x] An end-to-end test follows a small claim from the queue to its steps, decision and payment
- [x] An end-to-end test follows a large claim: the payment is refused, a handler signs off in the browser, and the payment appears
- [x] An end-to-end test opens the instructions
- [x] `npm run e2e` passes while `npm run dev` is running, and leaves `undercover.db` unchanged
- [ ] After a reset, `uv run -m agent` works all 25 claims. Every claim is decided or waiting for sign-off, with a reason and a policy section. Not done yet: OpenRouter's limit of 50 free requests a day stopped the run after 8 claims, CLM-1001 to CLM-1008. Those 8 meet this criterion
- [ ] After that run, no payment over $1,000 exists without a sign-off, and every approval for $1,000 or less is paid. True of the 8 claims: 6 were paid and 2 wait for sign-off
- [x] `docs/STATUS.md` lists the commands to run the app, work the queue, work one claim, reset the queue and run the checks
- [x] `npm run check` passes

At the end I reset the queue, so you start with 25 waiting claims.

## Known limits of the pilot

- **Some claims need the claims manual**, which the pilot leaves out, so the agent won't match the handlers on all of them.
- **The backend checks the payout against the limit and not against the policy.** A wrong payout of $1,000 or less would be paid without a person seeing it.
- **Without sign-in, a sign-off records the name that was picked.** The agent has no sign-off tool, but anyone who can reach the API can sign off.

## Not in this plan

- Comparing the agent's decisions with the handlers'. `data/evals/` stays closed, and the last phase reports what the agent decided without scoring it.
- Starting the agent from the dashboard, sending a claim back to the agent, and everything under "Not for now" in the spec.
