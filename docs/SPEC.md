# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. We start it once and it works every waiting claim, choosing the order itself, then finishes with a short summary. We can also cap a run at a number of claims, or run it on one named claim.

The agent plans its work as a to-do list and keeps it up to date. It hands each claim to a fresh helper, which reports back in a line. For each claim it should:

- read the claim, the customer's policy and claim history
- look up the sections it needs in the policy wording and the claims manual, as a handler would
- approve, decline or refer the claim
- work out the payout with our payout rules when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy wording or the manual

When a payout is over $1,000, the agent stops work on that claim, waits for a handler and gets on with the queue. As soon as a handler signs off, it picks the claim up from where it stopped and pays it. Until then the claim shows as waiting for sign-off, and between the sign-off and the payment as in progress.

The agent's work survives a restart. If it is stopped partway through a claim, the next run carries on from where it got to, before it takes any new claims, and that doesn't count as a failed try. The same goes for a claim signed off while the agent wasn't running. A claim carried on this way doesn't count towards the run's cap.

Our goal is to handle claims straight through, as accurately as our handlers do.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, decided or left for a handler.
- Each claim in full, with the agent's decision and its reasons.
- What the agent is doing on a claim while it works, step by step, including the sections it read.
- The agent's to-do list for the current run, with each item to do, in progress, done or left for a handler.
- The agent's instructions for running the queue and for working a claim, read only.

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