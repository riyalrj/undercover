"""Score the agent's decisions against the handlers' own, with our team's measures."""

from collections.abc import Sequence
from statistics import fmean
from typing import NamedTuple

from backend.models import Decision, EvaluatedClaim, Scores

WRONGFUL_DECLINE = 1500
NEEDLESS_REFERRAL = 50


class Answer(NamedTuple):
    """A decision on a claim, with its payout."""

    decision: Decision
    payout: float


def answer(decision: Decision | None, payout: float | None) -> Answer:
    """Return the agent's answer. A claim it didn't decide counts as a referral."""
    return Answer(decision or "refer", payout or 0)


def is_right(agent: Answer, handler: Answer) -> bool:
    """Say whether the decisions match, with payouts within a dollar."""
    same = agent.decision == handler.decision
    return same and abs(agent.payout - handler.payout) <= 1


def cost_of_mistake(agent: Answer, handler: Answer) -> float:
    """Return what the agent's answer costs us against the handler's."""
    if agent.decision == handler.decision:
        return abs(agent.payout - handler.payout)
    if agent.decision == "decline":
        return WRONGFUL_DECLINE
    return agent.payout if agent.decision == "approve" else NEEDLESS_REFERRAL


def average(runs: Sequence[Scores]) -> Scores:
    """Return the average of each measure over some evaluations.

    One with no graded claims has no grade, so it is left out of the average grade.
    """

    def mean(name: str) -> float | None:
        values = [getattr(scores, name) for scores in runs]
        found = [value for value in values if value is not None]
        return fmean(found) if found else None

    return Scores.model_validate({name: mean(name) for name in Scores.model_fields})


def score(claims: Sequence[EvaluatedClaim]) -> Scores:
    """Return the measures for a finished evaluation."""
    pairs = [
        (
            answer(claim.decision, claim.payout),
            Answer(claim.handler_decision, claim.handler_payout),
        )
        for claim in claims
    ]
    graded = [claim.grade.score for claim in claims if claim.grade]
    return Scores(
        decision_accuracy=fmean(agent.decision == by.decision for agent, by in pairs),
        accuracy=fmean(is_right(*pair) for pair in pairs),
        grade=fmean(graded) if graded else None,
        cost_of_mistakes=sum(cost_of_mistake(*pair) for pair in pairs),
        straight_through_rate=fmean(agent.decision != "refer" for agent, _ in pairs),
        model_cost_per_claim=fmean(claim.cost for claim in claims),
        seconds_per_claim=fmean(claim.seconds for claim in claims),
    )
