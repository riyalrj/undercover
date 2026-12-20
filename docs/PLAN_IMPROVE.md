# Plan: an improver for the claim agent, and handlers who sign in

This plan builds what `docs/IMPROVE.md` asks for. Handlers sign in. The claim agent's instructions, model and reasoning effort are kept in versions. A judge grades the agent's explanations. A second agent, the improver, proposes better versions, a handler approves or rejects each one, and code keeps it or rolls it back.

It builds on the product as it stands after `docs/PLAN_SWARM.md`.

> **SIDENOTE from the brief:** For consistency with the course, please read `labs/week2day5.ipynb` and build the judge, the configuration's versions and the improver in the same style as the lab. Where the lab and this brief differ, follow the brief.

**Phase 1 needs some setup from you before you can use the dashboard again.** See "Before we start" at the end.

## How it fits together

```
  Dana signs in ----> Supabase Auth ----> access token
        |
        v
  Improvement page: start a round, approve, reject, stop
        |  with the token
        v
     backend: checks the handler, and holds the versions, the recipe, the settings,
        |     the rounds, the rule, the spending limit and the judge
        |  "start a round", "approved by Dana"
        v
  agent's service: one thing at a time
        |
        +--> first evaluations, when the current version needs them
        |
        +--> improver (an agent) ---- read_results
                  |                   propose_change    waits for a handler
                  |                   run_evaluation    the dispatcher, three times
                  |                   propose_recipe    waits for a handler
                  v
             its saved progress on Supabase, and one Langfuse session for each round
```

The improver only proposes. The backend creates a version when a handler's approval is recorded, works out the scores, applies the rule and changes the current version.

### The stages of a round

| Stage on the page | What is happening | What ends it |
|---|---|---|
| First evaluations, 1 to 3 of 3 | The current version gets the scores it lacks | They finish |
| The improver is working | It reads the results and writes a change | It proposes one, or finishes |
| A change is waiting for approval | Nothing runs. Dispatches and evaluations can | A handler approves or rejects it |
| Evaluations, 1 to 3 of 3 | The new version works one evaluation set and two held-out sets | They finish |
| The verdict | Kept or rolled back, and why. The improver writes its new recipe | It proposes one, or finishes |
| A recipe is waiting for approval | Nothing runs | A handler approves or rejects it |
| Finished or stopped | | |

A restart of the service stops a round that was working. A round that was waiting carries on.

### What we record

| Table | Holds | |
|---|---|---|
| `configurations` | Each version: instructions, model, reasoning effort, the version it was made from, reason, who proposed it, who approved it and when, and whether it was kept | New |
| `recipes` | Each version of the recipe, with the same details | New |
| `rounds` | Stage, thread, recipe version, a copy of the settings, the version tried, held-out scores before and after, the verdict and why, the proposal that is waiting, who started and stopped it | New |
| `reviews` | Each approval and rejection: what was proposed, the decision, the reason, the handler and the time | New |
| `round_work` | The tokens and cost of each of the improver's model calls | New |
| `grades` | For each claim in an evaluation: the letter, the score, the two checks and the judge's cost | New |
| `settings` | One row for each change, with the handler and the time. The last row is the current one | Replaces the single number |
| `runs` | The configuration's version, and the round if it has one | Two columns added |
| `claims` | The approval limit that applied when the claim was decided | One column added |
| `answers` | The handlers' reasons and references | Two columns added |

### The API

For handlers. All but the reads check the signed-in handler, and those marked * need one who can sign off over the limit.

| Operation | Route | Change |
|---|---|---|
| `get_me` | `GET /api/me` | New. Who is signed in and what they may do |
| `sign_off_claim` * | `POST /api/claims/{claim_id}/sign-off` | No longer takes a handler id |
| `start_dispatch`, `start_evaluation` | as today | Need a signed-in handler |
| `list_configurations`, `get_configuration` | `GET /api/configurations`, `.../{version}` | New. Every version with its held-out scores, and one with its diff |
| `list_recipes` | `GET /api/recipes` | New. Each with its diff |
| `get_settings`, `change_settings` * | `GET`, `PUT /api/settings` | New |
| `list_rounds`, `get_round` | `GET /api/rounds`, `.../{round_id}` | New |
| `start_round` *, `stop_round` * | `POST /api/rounds`, `.../{round_id}/stop` | New |
| `decide_proposal` * | `POST /api/rounds/{round_id}/approval` | New. Passes the answer and the handler to the agent's service |
| `list_handlers`, `get_instructions` | | Gone |

For the agent's service, open until Week 3 like its other writes:

| Operation | Route | |
|---|---|---|
| `get_run_configuration` | `GET /api/runs/{run_id}/configuration` | The version a run uses, with no scores |
| `get_current_configuration` | `GET /api/configuration` | The same for one named claim |
| `record_round`, `record_round_evaluation`, `get_results`, `record_round_work`, `record_proposal`, `record_review`, `record_verdict`, `finish_round` | under `/api/rounds` | What the improver's part of the service needs |

The agent's service gains `POST /rounds` and `POST /rounds/{round_id}/approval`.

### Where this differs from the lab

The names `judge`, `compare`, `keep_or_roll_back`, the four tools, the rubric, the three questions, the first recipe and the numbers in the settings follow the lab.

| The lab | This build | Why |
|---|---|---|
| The tools change lists in memory | They call the backend, which owns the versions and the rule | The brief |
| `propose_change` saves the version | Recording the handler's approval creates it, with their name | The brief: the decision is recorded before the improver carries on |
| Version 1's evaluations are run by hand | The round runs the ones that are missing | The brief |
| The evaluations are in the improver's trace | Each claim keeps its own session, tagged with the run and the round | The brief |
| A grade that fails stops the cell | The claim shows as not graded | The brief |
| Rule: plain decimals | The same rule, with differences rounded to nine places | See the table below |

## What I tested before planning

I ran these in throwaway scripts outside the project, with stub models and stand-ins. On Supabase I only read public settings and counts.

| Question | Result | What the plan does |
|---|---|---|
| Does your Supabase project sign with asymmetric keys? | Yes, ES256 | Follows the brief. No secret is needed |
| Can the publishable key, which every browser gets, read our tables? | No. The `undercover` schema isn't exposed, and its roles have no rights there | Nothing to change |
| Does PyJWT turn away a token that is expired, for another audience, signed by somebody else or signed another way? | Yes, all four | Only allows ES256 and RS256 |
| What if this computer's clock is slow? | **A clock 2 seconds behind refuses a good sign-in** | Allows 30 seconds of difference |
| What does `signOut()` do? | It signs the handler out of every browser | Signs out of this browser only |
| Do the pauses survive a new process, and does a rejection's reason reach the improver? | Yes, both | Uses `HumanInTheLoopMiddleware` as the brief says |
| Can a model that isn't allowed go back without a handler seeing it? | Yes, with the middleware's `when` setting | Uses it |
| What if the models allowed change while a proposal waits? | **The handler's rejection is lost.** The check runs again after the pause, and the tool runs as if approved | The check reads only the round's own copy of the settings, which can't change |
| Does the cap on model calls hold across a pause? | Yes | Uses `ModelCallLimitMiddleware` for the whole round |
| Do the claims' graphs save into the improver's thread? | Yes, unless they run in a fresh context | Runs them in one, as the brief says |
| How long do 25 gradings at once take? | 1 second when each takes 0.3. With five that hang, 10.3 seconds | The brief's 10 seconds and no retries |
| Is the lab's rule right at its exact limits? | **No. Of the 92 ways two versions can be exactly 10 points apart, it misjudges 15.** Such as 0.34 to 0.24, which it calls worse than the tolerance | Rounds the difference first. All 92 are then right |
| Can one trip record a claim's work and say whether its round was stopped? | Yes | A stop costs no extra trips |

## Choices to review

1. **A version is compared with the one it was made from.** After version 2 is rolled back, version 3 is made from version 1. Comparing 3 with 2 would show the removal of rules that nobody is using. The page says which version it compares with.
2. **A diff marks the words that changed.** The instructions are long paragraphs, up to 376 characters on one line, so a diff of whole lines would leave the handler hunting for a changed word. `difflib` finds both.
3. **All three evaluations are costed before the first one starts.** The round needs all three for a verdict, so it shouldn't spend money on one it can't use. If they don't fit, the version is rolled back.
4. **A limit reached partway mostly shows in the next evaluation.** With 25 at once, all 25 claims of an evaluation start together and finish. The improver may still finish its recipe, which costs a fraction of a cent.
5. **A round whose first evaluations are cut short is stopped,** because there is nothing to compare a change with.
6. **An approved version that is never evaluated is rolled back.** The improver could end its turn early. The current version stays.
7. **One change and one recipe for each round.** After the verdict, another change goes back to the improver. After a rejection, it may propose again.
8. **Stopping a round lets each model call in hand finish, and starts no other.** Their cost is still recorded. The page shows it as stopped at once, and the next start is accepted when those calls end.
9. **The approval limit is stored with each decision.** Otherwise raising the limit would let the agent pay a claim that is waiting for a sign-off, and lowering it would block one that has just been approved.
10. **With `MODEL_NAME` set, no claim is graded at all.** An undecided claim is normally an F. If only those were graded, the average would come from the failures alone.
11. **The claim agent's client can only call the paths it needs.** Ours is one general function, so a list of allowed paths does what separate functions do in your team's build. The improver's calls are in `agent/rounds.py`.
12. **The dispatcher fetches the configuration once and sends it with each claim,** as the lab does. That saves a trip to the database for each claim.
13. **Accuracy and the grade are two small charts side by side.** One runs to 100% and the other to 3, so a shared chart would mislead. Each shows its objective as a line.

## Phase 1: Handlers sign in

**Builds:** the sign-in page, the check in the backend, and a sign-off that records who is signed in.

- `backend/sign_in.py` checks the token against the project's public keys and finds the handler by email. The dashboard's Supabase client is in `dashboard/src/auth.ts`, the only file that uses it.
- Marcus Oyelaran and Priya Raman can no longer sign off over the limit, in `data/handlers.json`. On a held payout, their page says what they can't do and why.
- `npm run dev` passes `.env` to Vite. Nothing else does, so the tests never see it.
- The end-to-end tests get a stand-in for Supabase Auth with a key of its own. They sign in once and keep the session.

**Why first:** the brief asks for it, and every later page is then built signed in.

**Success criteria**

As tests:

- [x] Every handler action is refused with no token, an expired one, one for another audience, one signed by another key and one signed another way. The test finds the actions from the API's schema, so it covers those added later
- [x] A clock 10 seconds behind is accepted. With the public keys out of reach, the answer says that sign-in can't be checked just now
- [x] A valid sign-in whose email isn't one of our handlers is refused, with a sentence that says so
- [x] Dana Whitfield's sign-off records their name. Marcus Oyelaran's is refused with the reason, and nothing is recorded
- [x] Component tests cover a wrong password, Supabase out of reach, a session that has ended, the header, signing out, and the held payout as Dana and as Marcus
- [x] The end-to-end tests sign in through the page, and a visitor who isn't signed in sees only the sign-in page
- [x] No test makes a request to Supabase or reads `.env`
- [x] `npm run check` passes

In the running app, once your setup is done:

- [x] Each of the three handlers signs in and out on Supabase, and stays signed in after the page is reloaded

## Phase 2: Versions of the configuration, and the settings

**Builds:** the versions, the Configuration page in place of Instructions, and the Settings page with the theme.

- Seeding makes version 1 from `backend/instructions/claim.md` with `openai/gpt-6-luna` at low reasoning effort. With `MODEL_NAME` set, that model is the only one allowed, at `default` and a price of 0, whatever a version says.
- Every dispatch and evaluation records its version, and the claim agent is built from it.
- `data/improvement.json` holds the lab's objectives, noise, tolerance and $0.50 limit, with 25 agents at once. `data/models.json` holds the three models, their efforts and their prices as numbers. The Settings page lists them, read only.
- The theme is light, dark or the same as the computer. It is kept in the browser and set before the page first shows, so there is no flash.

**Success criteria**

As tests:

- [x] After seeding, version 1 is today's instructions, model and effort, and is the current version
- [x] A dispatch and an evaluation record the version they used. A claim is worked with that version's instructions, model and effort, even if another becomes current meanwhile
- [x] What the claim agent fetches holds the version, instructions, model and effort, and nothing else
- [x] The claim agent's client refuses every path to the scores, the handlers' decisions, the rounds and the settings, and no module of the claim agent imports the improver's client
- [x] With a new approval limit of $500, the next $800 approval waits for a sign-off. An $800 approval made before the change is still paid, and a $2,240 one still waits after the limit goes up to $3,000
- [x] A change to the settings records the handler and the time. It is refused for Marcus, and a floor of 101% or 26 agents is refused for everyone
- [x] With `MODEL_NAME` set, the one model allowed is that one, at `default` and $0
- [x] Component tests cover both pages, the diff, the confirmation before a change is saved, the settings as Marcus sees them, and the theme
- [x] An end-to-end test changes a setting and switches the theme, and both are still there after a reload
- [x] `npm run check` passes

## Phase 3: The judge

**Builds:** `backend/judge.py`, the grades, and the grade on the scoreboard and on an evaluation's page.

- Finishing an evaluation reads its claims, grades them in parallel and then saves everything at once. No connection to the database is held while the judge works.
- Seeding loads the handlers' reasons and references. I open `data/evals/` for this, as the brief allows, and only so that code can load it. I won't read the reasons, and I won't change the instructions because of them.
- The judge's address is read once from `UNDERCOVER_JUDGE`, or is `https://openrouter.ai`. The end-to-end tests point it at a stand-in.

**Success criteria**

With a stub judge, as tests:

- [x] The judge is sent the handler's decision, reason and reference, and the agent's decision, reason and section, with the lab's rubric and three questions. I check these once against the notebook's own cells
- [x] A score of 1.4 whose most likely level is F shows as F, where rounding would give C
- [x] An undecided claim gets an F, and the judge isn't asked. A claim the judge fails on shows as not graded and is left out of the average. An evaluation with no graded claims has no grade
- [x] The judge's cost is shown apart from the claim agent's, and isn't in the cost per claim
- [x] With five gradings that hang, an evaluation of 25 claims finishes within 20 seconds, and other requests are answered meanwhile
- [x] With `MODEL_NAME` set, the judge isn't called and every claim shows as not graded
- [x] Nothing the claim agent can read holds a handler's reason or a grade
- [x] Component and end-to-end tests cover the average, the letters, the two checks as yes or no, and a claim that isn't graded
- [x] `npm run check` passes

## Phase 4: The improver

**Builds:** the rounds and the rule in the backend, `agent/improver.py` with its client, and its place in the agent's service. This phase has no page.

- `backend/rule.py` holds `compare` and `keep_or_roll_back` from the lab. It is a small file with no database, so every case can be worked out by hand.
- The improver's instructions say what it is for, what the claim agent works from and that a change never names a claim. The recipe goes in as it is, from `backend/instructions/recipe.md`.
- The service keeps its one lock, and now knows what holds it, so a refusal can say "An evaluation is running".
- A model that is busy is waited for, as it is for the claim agent. Any other failure stops the round, and the page shows why.

**Success criteria**

With stub models and a stub judge, as tests:

The rule:

- [x] A version is kept and one is rolled back, with every measure worked out by hand. Cost and time are compared as fractions, accuracy and the grade as differences
- [x] Each reason to roll back has a case: an objective missed, a measure worse than its tolerance, nothing better than its noise, no grade, and evaluations that were stopped or couldn't be afforded
- [x] Exactly at the noise or the tolerance, all 92 pairs of accuracies give the right answer
- [x] A version's scores count only the whole-set evaluations that rounds ran on it. One started on the Scoreboard, a tiny one and a stopped one change nothing

The round:

- [x] A whole round goes from the start to a kept version and a new recipe, then a second one from that version and recipe. A current version with scores needs no first evaluations, and one that has only some gets only the rest
- [x] A proposal changes nothing until it is approved. A rejection's reason reaches the improver, which proposes again. A model that isn't allowed goes back to it with no handler asked
- [x] What the improver reads holds the claims it got wrong and the five right ones with the lowest grades, with the handlers' reasons. Nothing from the held-out set is in it but the scores. The test looks for every held-out claim id and reason
- [x] An approval during a dispatch is refused, names the dispatch, and leaves nothing recorded. The same approval works once the dispatch is over
- [x] A dispatch and an evaluation can run while a round waits for a handler
- [x] Only one round can be open. With a round open, another start is refused
- [x] A round that finds nothing to propose finishes with no version tried

Limits, stops and restarts:

- [x] An evaluation that would go over the round's limit is refused, and its version is rolled back. One cut short by the limit shows as stopped, with no new claims started
- [x] For a model with no runs yet, the estimate is the current model's, scaled by the larger price ratio. A case is worked out by hand
- [x] A round's cost is its model calls, its evaluations and the judge, added up by hand
- [x] Stopped before its verdict, a round leaves the current version as it was. Stopped after, it keeps it. After a stop, no claim and no model call starts, and the next dispatch is accepted
- [x] After a restart, a waiting round can be approved and carries on with the same conversation. One that was working shows as stopped
- [x] A round keeps its settings when they change partway
- [x] The improver makes at most 30 model calls in a round, counted across its pauses, and only asks for one tool at a time
- [x] The improver's traces share one session named after the round. Its evaluations' claims are tagged with the run and the round
- [x] `npm run check` passes

## Phase 5: The Improvement page

**Builds:** the page where a handler runs a round.

- At the top, the open round: its stage, what it has spent of its limit, and a button to stop it. A change that is waiting shows the improver's reason, the diff, and the model and effort before and after.
- Below it, the two charts, the rounds so far, newest first, and the recipe's versions. Recipes and configurations share one diff.
- Starting, approving, rejecting and stopping each ask for confirmation in the dashboard's own dialog, which says what will happen. A rejection needs a reason.
- Handlers who can't approve over the limit see everything, with a sentence on what they can't do and why.

**Success criteria**

- [x] Component tests cover every stage, a round with no version tried, one that failed, the page before any round, and the page as Marcus sees it
- [x] Component tests cover approving, rejecting without and with a reason, and a refusal from the service, which the page shows
- [x] An end-to-end test plays a round through the API. The handler approves the change in the browser, the stand-in for the service receives the approval with Dana's name, and the page follows to the verdict and the new version
- [x] The charts can be read without color: each point is labeled, and the same numbers are in the table of rounds
- [x] The dialogs work from the keyboard: focus goes in, Escape closes, and focus returns to the button
- [x] `npm run check` passes

## Phase 6: The look of the whole dashboard, the documents and the live runs

**Builds:** one standard for every page, then the documents and the checks on the real services.

- Every page gets the same header with its purpose, the same spacing, buttons and tables, and the same loading, empty and error states. Nothing on the existing pages works differently.
- `docs/SPEC.md` gets the two changed rules, the sign-in, the improver and what the team needs to see. `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it then is.
- The brief names rules 7, 13 and 14 of `docs/CODE_STANDARDS.md`. Ours has eight rules, so rule 7 gains the agent's sixth part, and I add two: who may call what, and that instructions to a model are written as goals.

**Success criteria**

- [x] `npm run check` passes with `.env` moved out of the way. I put it back straight after
- [x] The tests of the existing pages pass with only the sign-in and the sign-off form changed in them. This phase changed none of them. Earlier phases also changed them for two things in the brief: the judge's grade on the Scoreboard, and the Configuration page in place of the instructions
- [x] At 1366 by 768, no page scrolls sideways
- [x] With a round running, nothing on the page moves when it refreshes. I measure this in the browser, and report the number
- [x] I take screenshots of every page in light and dark. A fresh subagent reviews them once as a senior product designer, as the brief asks, and I fix what it finds
- [x] The documents match the product

On Supabase, with the real sign-in and Langfuse, after one `npm run seed`. **The replies of the claim agent, the improver and the judge are scripted,** so this costs nothing and its scores mean nothing. I ran these with the tests' stand-in for the sign-in, as the real one wasn't set up yet. The backend checked its signed tokens the same way. The sign-in on Supabase itself was checked afterwards, as phase 1 says:

- [x] As Dana, two rounds run from the Improvement page. I reject the first proposal with a reason and approve the next, and approve the rest. The page follows each round as it happens
- [x] Afterwards the rounds show the scores before and after, the verdict and the cost, and the Configuration page shows the versions and their diffs
- [x] The service is restarted while a change waits for approval, and the round carries on
- [x] Through Langfuse's API, each round's improver traces are in one session, and its claims are found by the round's tag
- [x] A dispatch at 25 runs on the current version. As Marcus, a payout waiting for a sign-off can't be signed off and the settings can't be changed. As Dana, the same payout is signed off and paid
- [x] The Supabase MCP server shows no more than 12 connections for `postgres` during a round

On the default model, after another `npm run seed`. **These need credit on the OpenRouter account**, so they stay unticked until there is some:

- [ ] The two rounds and the dispatch above, with GPT-6 Luna and Jev
- [ ] I report how far version 1's two held-out runs differed on each measure, beside the noise and the tolerance
- [ ] I report what it all spent. The brief expects under $1

At the end I seed again, so you have 25 waiting claims, version 1 and no rounds.

## Before we start

**Setting up the sign-in is yours to do.** It is in the last section of `labs/week2day5free.ipynb`, "Setting up for the product". I checked where it stands:

| Step | Now |
|---|---|
| The three handlers as users in Supabase, with one password | Not there. The project has no users |
| **Allow new users to sign up** turned off | Still on |
| `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` and `HANDLER_PASSWORD` in `.env` | Not there |
| Asymmetric signing keys | Ready |
| A credit limit on the OpenRouter key | Optional while you stay on the free model |

The lab's last cells check the first four for you.

I can build all six phases and run every test without this. From phase 1 on, though, **you can't get past the sign-in page until it's done**, and the live checks wait for it too.

**The tables change, so the dashboard needs one `npm run seed` after the build.** It clears the evaluation from the free model, which had decided one claim of five. All 25 claims are waiting today, so nothing else is lost.

## The free model

With `MODEL_NAME=openrouter/free` you can sign in, change the settings, work claims, run a tiny evaluation and see every page. The brief says not to run rounds on it, for good reason: a first round works 150 claims, and the free models allow 50 requests a day. The judge has no free version, so claims show as not graded, and a version without a grade is always rolled back.

## Known limits

- **Time per claim may decide too much.** On your database in Ireland, claims took 21 seconds at 3 at once and 36 to 39 at 25, much of it waiting for connections. The lab's 15% noise and 25% tolerance on time were measured without a database. The two held-out runs of version 1 will show how far time moves by itself, and Dana can then change the numbers on the Settings page.
- **Two runs of 25 claims are still a small sample.** A lucky version can get through, as the lab says.
- **Reading needs no sign-in at the backend.** The pages ask for one and so does every action, but anyone who can reach the API can read it. The agent's own calls are open too. Both are for Week 3, before it goes on the internet.
- **The Decisions endpoint is in alpha.** If it changes, one file changes.

## Not in this plan

- The API key for the agent, the check for hidden instructions and anything on AWS, which are Week 3's briefs.
- The lab's challenges: the short policy wording as a choice, and two models with a rule between them.
- The README on your GitHub page, and pushing this branch. I can do both after the build if you want.
