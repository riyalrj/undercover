# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. A handler starts a dispatch from the queue page and chooses how many claims are worked at once, from 1 to 25. The dispatch works every claim left in progress, then every waiting one, oldest first, and ends with a summary from our records. Only one dispatch or evaluation runs at a time. We can also run the agent on one named claim.

Each claim is worked from a clean start by a claim agent of its own. For each claim it should:

- read the claim, the customer's policy and claim history
- look up the sections it needs in the policy wording and the claims manual, as a handler would
- approve, decline or refer the claim
- work out the payout with our payout rules when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy wording or the manual

When a payout is over the approval limit, the agent stops work on that claim and waits for a handler, while the other claims carry on. As soon as a handler signs off, it picks the claim up from where it stopped and pays it. Until then the claim shows as waiting for sign-off, and between the sign-off and the payment as in progress.

The agent's work survives a restart. If it is stopped partway through a claim, the next dispatch carries on from where it got to, before it takes any new claims, and that doesn't count as a failed try. The same goes for a claim signed off while the agent wasn't running, and for a claim whose model was too busy for too long.

Our goal is to handle claims straight through, as accurately as our handlers do. To see how close we are, a handler starts an evaluation: the agent works copies of claims that our handlers have already decided, and we compare the two. The copies never show in the queue, and nobody signs them off. A judge, a model made for grading, compares the reason the agent gives with the handler's, and gives it a grade from F to A.

## The improver

A second agent, the improver, makes the claim agent better. The claim agent's instructions, model and reasoning effort are one configuration, kept in versions, and every dispatch works with the current one. A handler starts a round on the Improvement page. The improver reads how the current version did, proposes a new one with its reason, and waits until a handler approves or rejects it. An approved version is evaluated, once on the evaluation set and twice on the held-out set. It becomes the current version only if it meets our objectives, at least one measure improves by more than its noise, and none gets worse by more than its tolerance. The improver then proposes a better recipe for its next round, which a handler decides on in the same way.

A round has a spending limit, and a handler can stop it. The improver can't change the objectives, the limits, the models allowed, the sets of claims or the judge.

## Who can do what

Handlers sign in with their email address and password. There is no sign-up. Every signed-in handler sees every page, and can start a dispatch or an evaluation. Only Dana Whitfield, our senior handler, can sign off a payout over the limit, start or stop a round, decide on what the improver proposes and change a setting. Where someone can't do something, the page says so and why, and the system refuses it as well.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- Each claim in full, with the agent's decision and its reasons.
- What the agent is doing on a claim while it works, step by step, including the sections it read.
- The latest dispatch: each of its claims and where it stands, its model cost and its time. At the end, how many claims were approved, declined and referred, each payout waiting for a sign-off, and each claim left for a handler or still in progress.
- A scoreboard of the evaluations: how often the agent's decision and payout match the handler's, the average grade of its explanations, the cost of its mistakes, the share of claims it didn't refer, and the model cost and time for a claim. Each evaluation opens to its claims, with the handler's decision beside the agent's and the judge's grade.
- The improver's rounds: where the open one has got to and what it has spent, what it proposes as a list of changes, how each version scored on the held-out claims, and every earlier round with its verdict and why.
- The claim agent's configuration, read only: the current version, every version with its held-out scores, and what each one changed.
- The settings: the approval limit, the objectives, the noise and the tolerance, the spending limit for a round, how many claim agents its evaluations use, and the models allowed. Each change records who made it and when.

## Rules

- A payout over the approval limit, $1,000 to start with, needs the sign-off of a handler who can approve over it. A new limit applies to the decisions recorded after it. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay.
- Decisions follow the policy wording, which always comes first, and the claims manual, which covers what the wording leaves open.
- A claim that fails before it is decided goes back in the queue to be tried again. A claim that fails twice is left for a handler. No claim is decided or paid twice.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The claim agent must never see them. The improver reads them for the evaluation set, and sees only the scores on the held-out set.
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-in for the agent. It calls the claims system from our own computers only, and reading from the system needs no sign-in either.
- No real payments.
- No messages to customers.