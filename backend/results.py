"""What the improver reads: how the current version is doing, and what it may change.

Of the held-out set, it sees the average scores and nothing else.
"""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection

from backend import configurations, evaluations, round_reports
from backend.database import rounds, runs
from backend.documents import contents
from backend.models import (
    Comparison,
    EarlierRound,
    EvaluatedClaim,
    Results,
    RoundSettings,
)

# How many of the claims that were right to show, starting with the lowest grade.
LEAST_WELL = 5
RULE = (
    "A new version is kept when it meets the objectives, at least one measure improves "
    "by more than its noise, and none gets worse by more than its tolerance. It is "
    "compared on the averages of its held-out evaluations. Accuracy and the grade are "
    "compared as differences, and cost and time as shares of the old value."
)


def comparisons(db: Connection, version: int) -> dict[str, list[Comparison]]:
    """Return the claims that the version's latest evaluation got wrong, and more.

    The others are the ones it got right but explained least well.
    """
    latest = evaluations.read(
        db,
        runs.c.claim_set == "evaluation",
        runs.c.version == version,
        *evaluations.COUNTED,
    )[0]
    reasons = {
        row["claim_id"]: row
        for row in evaluations.explanations(db, latest.run_id, "finished")
    }

    def beside(claim: EvaluatedClaim) -> Comparison:
        row = reasons[claim.claim_id]
        agent = {
            "decision": claim.decision,
            "payout": claim.payout,
            "reason": claim.reason,
            "section": row["policy_section"],
        }
        handler = {
            "decision": claim.handler_decision,
            "payout": claim.handler_payout,
            "reason": row["handler_reason"],
            "reference": row["handler_reference"],
        }
        return Comparison.model_validate(
            {
                "claim_id": claim.copy_of,
                "summary": claim.summary,
                "agent": agent,
                "handler": handler,
                "judge": claim.grade,
            }
        )

    graded = [
        (claim.grade.score, claim)
        for claim in latest.claims
        if claim.correct and claim.grade
    ]
    graded.sort(key=lambda each: each[0])
    return {
        "wrong": [beside(claim) for claim in latest.claims if not claim.correct],
        "explained_least_well": [beside(claim) for _, claim in graded[:LEAST_WELL]],
    }


def earlier(row: dict[str, Any]) -> EarlierRound:
    """Return what an earlier round tried, with why its proposals were rejected."""
    rejected = [each.reason for each in row["reviews"] if each.decision == "reject"]
    return EarlierRound.model_validate({**row, "rejected_because": rejected})


def get_results(db: Connection, round_id: int) -> Results:
    """Return everything the improver reads in a round."""
    found = round_reports.read(db, rounds.c.round_id <= round_id)
    if not found or found[0]["round_id"] != round_id:
        raise HTTPException(404, f"There is no round {round_id}.")
    this, *before = found
    agreed = RoundSettings.model_validate(this["settings"])
    current = configurations.current(db)
    version = current["version"]
    scores = {
        claim_set: evaluations.averages(db, claim_set, runs.c.version == version)
        for claim_set in ("evaluation", "held_out")
    }
    return Results.model_validate(
        {
            "current_version": {**current, **configurations.model_for(current)},
            "contents_added_to_the_instructions": contents(),
            "scores": {name: each[version] for name, each in scores.items()},
            **comparisons(db, version),
            "earlier_rounds": [earlier(row) for row in before],
            "objectives_on_the_held_out_set": agreed.objectives,
            "noise": agreed.noise,
            "tolerance": agreed.tolerance,
            "rule": RULE,
            "spending_limit_left": agreed.round_spending_limit - this["cost"],
            "models_allowed": agreed.models,
        }
    )
