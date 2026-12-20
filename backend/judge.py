"""The judge, which grades the agent's explanations against our handlers' own reasons.

It is Jev, a decision model, and this is the only place that calls it, as its endpoint
is in alpha.
"""

import logging
import os
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from typing import Any

from openrouter import OpenRouter
from sqlalchemy import RowMapping

from backend import settings
from backend.models import ClaimGrade

JEV = "typesafe/jev-1.13"
ADDRESS = os.getenv("UNDERCOVER_JUDGE", "https://openrouter.ai")
TIMEOUT_MS = 10_000

# Jev numbers the grades by their position in the list, so F is 0 and A is 3.
RUBRIC = {
    "F": "different grounds from the handler's reason, or it contradicts the handler's "
    "reason",
    "C": "partly the same as the handler's reason: one of the handler's grounds or the "
    "section is missing, or it adds a ground the handler did not give",
    "B": "the same grounds and the same section of the policy wording as the handler's "
    "reason",
    "A": "the same grounds and section as the handler's reason, and clearly better "
    "expressed: clearer for the customer, with the section and the figures, shorter, "
    "and no jargon",
}
GRADES = list(RUBRIC)
QUESTIONS: dict[str, Any] = {
    "grade": {
        "type": "score",
        "instructions": "An expert claims handler decided a travel insurance claim and "
        "gave `handler.reason`, resting on `handler.reference`. Grade how well "
        "`agent.rationale` explains the same decision.",
        "criteria": [f"{letter}: {text}" for letter, text in RUBRIC.items()],
    },
    "same_grounds": {
        "type": "noul",
        "instructions": "`agent.rationale` gives the same main grounds for the "
        "decision as `handler.reason`",
    },
    "same_section": {
        "type": "noul",
        "instructions": "`agent.rationale` refers to the same section of the policy "
        "wording as `handler.reference`",
    },
}
UNDECIDED = ClaimGrade(letter="F", score=0, same_grounds=0, same_section=0, cost=0)

logger = logging.getLogger(__name__)


@cache
def client() -> OpenRouter:
    """Return the client for OpenRouter, with the key from OPENROUTER_API_KEY."""
    return OpenRouter()


def state(claim: RowMapping) -> dict[str, Any]:
    """Put the agent's explanation beside the handler's.

    The questions look for the section in the agent's rationale, so it goes there.
    """
    return {
        "handler": {
            "decision": claim["handler_decision"],
            "reason": claim["handler_reason"],
            "reference": claim["handler_reference"],
        },
        "agent": {
            "decision": claim["decision"],
            "rationale": f"{claim['reason']} ({claim['policy_section']})",
        },
    }


def ask(claim: RowMapping) -> ClaimGrade:
    """Ask the judge to grade one explanation."""
    response = (
        client()
        .alpha.decisions.create(
            model=JEV,
            state=state(claim),
            questions=QUESTIONS,
            server_url=ADDRESS,
            timeout_ms=TIMEOUT_MS,
            retries=None,
        )
        .model_dump()
    )
    answers = response["answers"]
    probabilities = answers["grade"]["probabilities"]
    most_likely = max(probabilities, key=probabilities.get)
    return ClaimGrade.model_validate(
        {
            "letter": GRADES[int(most_likely)],
            "score": answers["grade"]["score"],
            "same_grounds": answers["same_grounds"]["noul"],
            "same_section": answers["same_section"]["noul"],
            "cost": response["usage"].get("cost") or 0,
        }
    )


def judge(claim: RowMapping) -> ClaimGrade | None:
    """Grade a claim, or return nothing if the judge can't."""
    if not claim["decision"]:
        return UNDECIDED
    try:
        return ask(claim)
    except Exception as error:
        logger.warning("%s wasn't graded. %s", claim["claim_id"], error)
        return None


def grade(claims: Sequence[RowMapping]) -> dict[str, ClaimGrade]:
    """Grade claims side by side, and return the grades by claim id.

    With MODEL_NAME set there is no judge, as it has no free version.
    """
    if settings.model_name() or not claims:
        return {}
    with ThreadPoolExecutor(len(claims)) as pool:
        grades = list(pool.map(judge, claims))
    return {
        claim["claim_id"]: graded
        for claim, graded in zip(claims, grades, strict=True)
        if graded
    }
