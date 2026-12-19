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

When a payout is over $1,000, the agent stops work on that claim and waits for a handler, while the other claims carry on. As soon as a handler signs off, it picks the claim up from where it stopped and pays it. Until then the claim shows as waiting for sign-off, and between the sign-off and the payment as in progress.

The agent's work survives a restart. If it is stopped partway through a claim, the next dispatch carries on from where it got to, before it takes any new claims, and that doesn't count as a failed try. The same goes for a claim signed off while the agent wasn't running, and for a claim whose model was too busy for too long.

Our goal is to handle claims straight through, as accurately as our handlers do. To see how close we are, a handler starts an evaluation: the agent works copies of claims that our handlers have already decided, and we compare the two. The copies never show in the queue, and nobody signs them off.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- Each claim in full, with the agent's decision and its reasons.
- What the agent is doing on a claim while it works, step by step, including the sections it read.
- The latest dispatch: each of its claims and where it stands, its model cost and its time. At the end, how many claims were approved, declined and referred, each payout waiting for a sign-off, and each claim left for a handler or still in progress.
- A scoreboard of the evaluations: how often the agent's decision and payout match the handler's, the cost of its mistakes, the share of claims it didn't refer, and the model cost and time for a claim. Each evaluation opens to its claims, with the handler's decision beside the agent's.
- The agent's instructions for working a claim, read only.

## Rules

- A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay.
- Decisions follow the policy wording, which always comes first, and the claims manual, which covers what the wording leaves open.
- A claim that fails before it is decided goes back in the queue to be tried again. A claim that fails twice is left for a handler. No claim is decided or paid twice.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- Amounts are in US dollars.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- No sign-in. Everyone who uses the screens sees everything.
- No real payments.
- No messages to customers.