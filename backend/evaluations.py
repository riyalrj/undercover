"""Evaluations: the agent works copies of claims that our handlers have decided."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, insert, select

from backend.database import answers, claims, grades, held_out_claims, runs
from backend.models import (
    ClaimGrade,
    ClaimSet,
    EvaluatedClaim,
    Evaluation,
    EvaluationSummary,
    RunStatus,
    Scores,
    StartEvaluation,
)
from backend.runs import SPENT, add_claims, length, record
from backend.scores import Answer, answer, average, cost_of_mistake, is_right, score


def record_evaluation(
    db: Connection,
    new: StartEvaluation,
    version: RowMapping,
    round_id: int | None = None,
) -> int:
    """Start an evaluation over new copies of a set's claims, oldest first."""
    run_id = record(db, version, round_id=round_id, **new.model_dump())
    originals = claims if new.claim_set == "evaluation" else held_out_claims
    query = (
        select(originals.c.claim_id, originals.c.filed)
        .join(answers, answers.c.claim_id == originals.c.claim_id)
        .where(answers.c.claim_set == new.claim_set)
        .order_by(originals.c.filed["submitted_on"].as_string(), originals.c.claim_id)
    )
    if new.tiny:
        query = query.where(answers.c.tiny)
    copies = [
        {
            "claim_id": (claim_id := f"{original.claim_id}-E{run_id}"),
            "filed": {**original.filed, "claim_id": claim_id},
            "evaluation_id": run_id,
            "copy_of": original.claim_id,
        }
        for original in db.execute(query)
    ]
    db.execute(insert(claims), copies)
    add_claims(db, run_id, [copy["claim_id"] for copy in copies])
    return run_id


# Match a claim in an evaluation with the handler's answer to it.
ANSWER = (answers.c.claim_set == runs.c.claim_set) & (
    answers.c.claim_id == claims.c.copy_of
)


def explanations(
    db: Connection, run_id: int, status: RunStatus
) -> Sequence[RowMapping]:
    """Return the agent's reasons beside the handlers', if a run has this status."""
    query = (
        select(
            claims.c.claim_id,
            claims.c.copy_of,
            claims.c.decision,
            claims.c.reason,
            claims.c.policy_section,
            answers.c.decision.label("handler_decision"),
            answers.c.reason.label("handler_reason"),
            answers.c.reference.label("handler_reference"),
        )
        .join(runs, runs.c.run_id == claims.c.evaluation_id)
        .join(answers, ANSWER)
        .where(runs.c.run_id == run_id, runs.c.status == status)
    )
    return db.execute(query).mappings().all()


def save_grades(db: Connection, graded: dict[str, ClaimGrade]) -> None:
    """Save the judge's grades by claim id."""
    rows = [
        {"claim_id": claim_id, **grade.model_dump()}
        for claim_id, grade in graded.items()
    ]
    if rows:
        db.execute(insert(grades), rows)


def evaluated(row: RowMapping) -> EvaluatedClaim:
    """Compare a claim with its answer, once it is decided or its evaluation is over."""
    correct = cost = grade = None
    if row["decision"] or row["run_status"] == "finished":
        pair = (
            answer(row["decision"], row["payout"]),
            Answer(row["handler_decision"], row["handler_payout"]),
        )
        correct, cost = is_right(*pair), cost_of_mistake(*pair)
    if row["letter"]:
        grade = ClaimGrade.model_validate({**row, "cost": row["judge_cost"]})
    return EvaluatedClaim(**row, correct=correct, cost_of_mistake=cost, grade=grade)


def to_evaluation(run: RowMapping, worked: list[EvaluatedClaim]) -> Evaluation:
    """Build an evaluation from its row and its claims, with its scores if it's over."""
    return Evaluation(
        **run,
        seconds=length(dict(run)),
        claims=worked,
        claims_worked=sum(
            claim.status not in {"waiting", "in_progress"} for claim in worked
        ),
        claims_in_total=len(worked),
        judge_cost=sum(claim.grade.cost for claim in worked if claim.grade),
        scores=score(worked) if run["status"] == "finished" else None,
    )


def read(db: Connection, *only: Any) -> list[Evaluation]:
    """Return the evaluations, newest first, with every claim read in one query."""
    found = select(runs).where(runs.c.claim_set.is_not(None), *only)
    evaluations = db.execute(found.order_by(runs.c.run_id.desc())).mappings().all()
    rows = db.execute(
        select(
            runs.c.run_id,
            runs.c.status.label("run_status"),
            claims.c.claim_id,
            claims.c.copy_of,
            claims.c.filed["summary"].as_string().label("summary"),
            claims.c.status,
            claims.c.decision,
            claims.c.payout,
            claims.c.reason,
            answers.c.decision.label("handler_decision"),
            answers.c.payout.label("handler_payout"),
            SPENT.c.started_at,
            SPENT.c.seconds,
            SPENT.c.cost,
            grades.c.letter,
            grades.c.score,
            grades.c.same_grounds,
            grades.c.same_section,
            grades.c.cost.label("judge_cost"),
        )
        .join(claims, claims.c.evaluation_id == runs.c.run_id)
        .join(answers, ANSWER)
        .outerjoin(grades, grades.c.claim_id == claims.c.claim_id)
        .outerjoin(
            SPENT,
            (SPENT.c.run_id == runs.c.run_id) & (SPENT.c.claim_id == claims.c.claim_id),
        )
        .where(*only)
        .order_by(claims.c.claim_id)
    )
    worked: defaultdict[int, list[EvaluatedClaim]] = defaultdict(list)
    for row in rows.mappings():
        worked[row["run_id"]].append(evaluated(row))
    return [to_evaluation(run, worked[run["run_id"]]) for run in evaluations]


# The evaluations that count for a version's scores: whole sets that rounds ran.
COUNTED = (
    runs.c.round_id.is_not(None),
    runs.c.tiny.is_(False),
    runs.c.status == "finished",
)


def averages(db: Connection, claim_set: ClaimSet, *only: Any) -> dict[int, Scores]:
    """Return each version's average scores on a set, over all that rounds ran."""
    scores: defaultdict[int, list[Scores]] = defaultdict(list)
    for each in read(db, runs.c.claim_set == claim_set, *COUNTED, *only):
        if each.scores:
            scores[each.version].append(each.scores)
    return {version: average(runs) for version, runs in scores.items()}


def list_evaluations(db: Connection) -> list[EvaluationSummary]:
    """Return every evaluation, newest first."""
    return [EvaluationSummary(**dict(evaluation)) for evaluation in read(db)]


def get_evaluation(db: Connection, run_id: int) -> Evaluation:
    """Return one evaluation with its claims, or a 404 if there isn't one."""
    found = read(db, runs.c.run_id == run_id)
    if not found:
        raise HTTPException(404, f"There is no evaluation {run_id}.")
    return found[0]
