"""What the dashboard shows of the improver's rounds."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, case, func, select

from backend import configurations, recipes, spending
from backend.database import claims, reviews, rounds, runs
from backend.database import configurations as versions
from backend.diffs import diff
from backend.models import Progress, Proposal, Review, Round, RoundSummary
from backend.records import name_of
from backend.rounds import NEEDED, lacking


def reviews_of(db: Connection, round_ids: list[int]) -> dict[int, list[Review]]:
    """Return what handlers decided in some rounds, oldest first."""
    decided: dict[int, list[Review]] = {round_id: [] for round_id in round_ids}
    query = select(reviews, name_of(reviews.c.reviewed_by))
    query = query.where(reviews.c.round_id.in_(round_ids)).order_by(reviews.c.review_id)
    for row in db.execute(query).mappings():
        proposal = row["proposal"]
        review = {"kind": proposal["kind"], "proposed_reason": proposal["reason"]}
        decided[row["round_id"]].append(Review.model_validate({**row, **review}))
    return decided


def read(db: Connection, *only: Any) -> list[dict[str, Any]]:
    """Return rounds, newest first, each with its version, its cost and its reviews."""
    query = (
        select(
            rounds,
            versions.c.model,
            versions.c.reasoning_effort,
            versions.c.reason,
            spending.COST,
            name_of(rounds.c.started_by).label("starter"),
            name_of(rounds.c.stopped_by).label("stopper"),
        )
        .outerjoin(versions, versions.c.version == rounds.c.version)
        .where(*only)
        .order_by(rounds.c.round_id.desc())
    )
    found = db.execute(query).mappings().all()
    decided = reviews_of(db, [row["round_id"] for row in found])
    return [
        {
            **row,
            "started_by": row["starter"],
            "stopped_by": row["stopper"],
            "spending_limit": row["settings"]["round_spending_limit"],
            "reviews": decided[row["round_id"]],
        }
        for row in found
    ]


def list_rounds(db: Connection) -> list[RoundSummary]:
    """Return every round, newest first."""
    return [RoundSummary.model_validate(each) for each in read(db)]


def progress(db: Connection, row: dict[str, Any]) -> Progress | None:
    """Say how far a round's newest evaluation has got, while they are going."""
    if row["stage"] not in {"first_evaluations", "evaluations"}:
        return None
    version = row["version"] or row["based_on"]
    worked = case((claims.c.status.not_in(["waiting", "in_progress"]), 1), else_=0)
    query = (
        select(runs.c.run_id, runs.c.status, func.sum(worked), func.count())
        .join(claims, claims.c.evaluation_id == runs.c.run_id)
        .where(runs.c.round_id == row["round_id"], runs.c.version == version)
        .group_by(runs.c.run_id, runs.c.status)
        .order_by(runs.c.run_id.desc())
    )
    newest = db.execute(query).first()
    if newest is None:
        return None
    run_id, status, claims_worked, claims_in_total = newest
    done = len(NEEDED) - len(lacking(db, version))
    return Progress(
        run_id=run_id,
        number=done + (status == "running"),
        claims_worked=claims_worked,
        claims_in_total=claims_in_total,
    )


def shown(db: Connection, row: dict[str, Any], recipe: str) -> Proposal | None:
    """Return what waits for a handler, with what it would change."""
    proposal = row["proposal"]
    if not proposal:
        return None
    before, model = recipe, {"model": None, "reasoning_effort": None}
    if proposal["kind"] == "change":
        version = configurations.find(db, row["based_on"])
        before, model = version["instructions"], configurations.model_for(version)
    return Proposal(
        **proposal,
        model_before=model["model"],
        reasoning_effort_before=model["reasoning_effort"],
        changes=diff(before, proposal["text"]),
    )


def get_round(db: Connection, round_id: int) -> Round:
    """Return a round in full, or a 404 if there isn't one."""
    found = read(db, rounds.c.round_id == round_id)
    if not found:
        raise HTTPException(404, f"There is no round {round_id}.")
    row = found[0]
    recipe = recipes.find(db, row["recipe_version"])["recipe"]
    return Round.model_validate(
        {
            **row,
            "recipe": recipe,
            "evaluation": progress(db, row),
            "proposal": shown(db, row, recipe),
        }
    )
