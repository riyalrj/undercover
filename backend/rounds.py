"""The improver's rounds, from the first evaluations to the verdict and a new recipe.

The improver only proposes. A version is made here, when a handler's approval is
recorded, and it is here that our rule keeps it or rolls it back.
"""

from typing import Any
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import (
    Connection,
    RowMapping,
    ScalarSelect,
    func,
    insert,
    select,
    update,
)

from backend import configurations, evaluations, recipes, settings, spending
from backend.database import answers, claims, now, reviews, round_work, rounds, runs
from backend.models import (
    ClaimSet,
    Handler,
    NewProposal,
    NewReview,
    NewRoundWork,
    RoundSettings,
    StartEvaluation,
    Verdict,
)
from backend.refusals import refuse
from backend.rule import keep_or_roll_back

OVER = ("finished", "stopped")
WAITING = {"change": "change_waiting", "recipe": "recipe_waiting"}
# The evaluations that a version needs before it can be compared with another.
NEEDED: tuple[ClaimSet, ...] = ("evaluation", "held_out", "held_out")


def stage_of(claim_id: str) -> ScalarSelect[str]:
    """Look up the stage of the round whose evaluation a claim belongs to, if any.

    One lookup sits inside the next, as SQLite can't tell a join's columns apart in
    what a write returns.
    """
    run = select(claims.c.evaluation_id).where(claims.c.claim_id == claim_id)
    number = select(runs.c.round_id).where(runs.c.run_id == run.scalar_subquery())
    stage = select(rounds.c.stage).where(rounds.c.round_id == number.scalar_subquery())
    return stage.scalar_subquery()


def check_start(db: Connection, run_id: int) -> None:
    """Refuse a claim whose round is over or has spent its limit."""
    query = select(rounds.c.stage, rounds.c.settings, spending.COST)
    query = query.join(runs, runs.c.round_id == rounds.c.round_id)
    found = db.execute(query.where(runs.c.run_id == run_id)).one_or_none()
    if found is None:
        return
    stage, agreed, cost = found
    if stage in OVER:
        refuse("Its round is over, so no more of its claims start.")
    if cost >= agreed["round_spending_limit"]:
        refuse("Its round has spent its limit, so no more of its claims start.")


def find(db: Connection, round_id: int) -> RowMapping:
    """Return a round, locked until this request has finished, or a 404."""
    query = select(rounds).where(rounds.c.round_id == round_id).with_for_update()
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"There is no round {round_id}.")
    return row


def find_open(db: Connection, round_id: int) -> RowMapping:
    """Return a round that is still open."""
    row = find(db, round_id)
    if row["stage"] in OVER:
        refuse(f"Round {round_id} is over.")
    return row


def save(db: Connection, round_id: int, **changes: Any) -> None:
    """Save where a round now stands."""
    db.execute(update(rounds).where(rounds.c.round_id == round_id).values(**changes))


def check_none_open(db: Connection) -> None:
    """Refuse to start a round while another is open."""
    query = select(rounds.c.round_id).where(rounds.c.stage.not_in(OVER))
    if number := db.execute(query).scalar():
        refuse(f"Round {number} is still open. Finish it or stop it first.")


def lacking(db: Connection, version: int) -> list[ClaimSet]:
    """Return the evaluations that a version still needs, in order."""
    query = select(runs.c.claim_set).where(runs.c.version == version)
    left = list(NEEDED)
    for claim_set in db.execute(query.where(*evaluations.COUNTED)).scalars():
        if claim_set in left:
            left.remove(claim_set)
    return left


def record(db: Connection, handler_id: str) -> int:
    """Start the record of a round, which keeps the settings as they are now."""
    check_none_open(db)
    based_on = configurations.current(db)["version"]
    agreed = RoundSettings.model_validate(settings.get(db).model_dump())
    new = insert(rounds).values(
        stage="first_evaluations" if lacking(db, based_on) else "improving",
        thread_id=str(uuid4()),
        recipe_version=recipes.current(db)["version"],
        settings=agreed.model_dump(),
        based_on=based_on,
        started_by=handler_id,
        started_at=now(),
    )
    return db.execute(new.returning(rounds.c.round_id)).scalar_one()


def was_cut_short(db: Connection, row: RowMapping, version: int) -> bool:
    """Say whether one of the round's evaluations of a version was stopped."""
    stopped = select(runs.c.run_id).where(
        runs.c.round_id == row["round_id"],
        runs.c.version == version,
        runs.c.status == "stopped",
    )
    return db.execute(stopped).first() is not None


def can_afford(
    db: Connection, row: RowMapping, version: RowMapping, needed: list[ClaimSet]
) -> bool:
    """Say whether evaluations are likely to fit in what is left of the round's limit.

    All that a version needs are counted together, as it can't be judged on some.
    """
    agreed = RoundSettings.model_validate(row["settings"])
    size = select(answers.c.claim_set, func.count()).group_by(answers.c.claim_set)
    sizes = {claim_set: count for claim_set, count in db.execute(size)}
    current = configurations.find(db, row["based_on"])
    each = spending.cost_per_claim(
        db,
        agreed.models,
        configurations.model_for(version)["model"],
        configurations.model_for(current)["model"],
    )
    spent = select(spending.COST).where(rounds.c.round_id == row["round_id"])
    left = agreed.round_spending_limit - db.execute(spent).scalar_one()
    return each * sum(sizes[claim_set] for claim_set in needed) <= left


def next_evaluation(db: Connection, round_id: int) -> int | None:
    """Start the next evaluation that a round needs, or return nothing.

    There is none when the version has them all, when one was cut short and when the
    rest would go over the round's limit. A round can't go on without its first ones.
    """
    row = find_open(db, round_id)
    first = row["stage"] == "first_evaluations"
    if not first and (row["version"] is None or row["kept"] is not None):
        refuse("There's no new version to evaluate. Propose a change first.")
    number = row["version"] or row["based_on"]
    version, needed = configurations.find(db, number), lacking(db, number)
    cut_short = was_cut_short(db, row, number)
    if needed and not cut_short and can_afford(db, row, version, needed):
        agents = row["settings"]["agents"]
        new = StartEvaluation(agents=agents, claim_set=needed[0], tiny=False)
        save(db, round_id, stage="first_evaluations" if first else "evaluations")
        return evaluations.record_evaluation(db, new, version, round_id)
    if first and needed:
        problem = (
            "The round reached its spending limit during its first evaluations."
            if cut_short
            else "The first evaluations would go over the round's spending limit."
        )
        end(db, row, "stopped", problem=problem)
    elif first:
        save(db, round_id, stage="improving")
    return None


def record_work(db: Connection, round_id: int, new: NewRoundWork) -> None:
    """Record what one of the improver's model calls used, even in a stopped round."""
    db.execute(insert(round_work).values(round_id=round_id, **new.model_dump()))


def check_change(row: RowMapping, new: NewProposal) -> None:
    """Refuse a second change in a round, and a model that isn't allowed."""
    if row["version"] is not None:
        refuse("This round has already tried a version.")
    allowed = {
        (each.model, effort)
        for each in RoundSettings.model_validate(row["settings"]).models
        for effort in each.reasoning_efforts
    }
    if (new.model, new.reasoning_effort) not in allowed:
        refuse(f"{new.model} at {new.reasoning_effort} isn't a model we allow.")


def propose(db: Connection, round_id: int, new: NewProposal) -> None:
    """Record what the improver proposes, which then waits for a handler."""
    row = find_open(db, round_id)
    if new.kind == "change":
        check_change(row, new)
    query = select(func.count()).where(reviews.c.round_id == round_id)
    proposal = {
        **new.model_dump(),
        "text": new.text.strip() + "\n",
        "number": db.execute(query).scalar_one() + 1,
    }
    save(db, round_id, stage=WAITING[new.kind], proposal=proposal)


def review(db: Connection, round_id: int, new: NewReview) -> None:
    """Record a handler's answer. An approval makes the new version or recipe."""
    row = find_open(db, round_id)
    proposal = row["proposal"]
    if not proposal:
        refuse("This round has nothing waiting for an answer.")
    if proposal["number"] != new.number:
        refuse("That proposal was answered already, and another one is waiting.")
    db.execute(
        insert(reviews).values(
            round_id=round_id,
            proposal=proposal,
            decision=new.decision,
            reason=new.reason,
            reviewed_by=new.handler_id,
            reviewed_at=now(),
        )
    )
    changes = {}
    if new.decision == "approve":
        origin = {
            "reason": proposal["reason"],
            "proposed_by": "The improver",
            "approved_by": new.handler_id,
        }
        if proposal["kind"] == "recipe":
            recipes.add(db, recipe=proposal["text"], **origin)
        else:
            changes["version"] = configurations.add(
                db,
                instructions=proposal["text"],
                model=proposal["model"],
                reasoning_effort=proposal["reasoning_effort"],
                based_on=row["based_on"],
                **origin,
            )
    save(db, round_id, stage="improving", proposal=None, **changes)


def record_verdict(db: Connection, round_id: int) -> Verdict:
    """Keep the version that a round tried, or roll it back, by our rule."""
    row = find_open(db, round_id)
    number, based_on = row["version"], row["based_on"]
    if number is None or row["kept"] is not None:
        refuse("There's no new version to judge. Propose a change first.")
    held_out = evaluations.averages(db, "held_out")
    before, after = held_out[based_on], None
    if not lacking(db, number):
        after = held_out[number]
        agreed = RoundSettings.model_validate(row["settings"])
        kept, why = keep_or_roll_back(after, before, agreed)
    elif was_cut_short(db, row, number):
        kept, why = False, "The round reached its spending limit in its evaluations."
    else:
        kept, why = False, "Its evaluations would go over the round's spending limit."
    configurations.settle(db, number, kept=kept)
    save(
        db,
        round_id,
        stage="verdict",
        held_out_before=before.model_dump(),
        held_out_after=after.model_dump() if after else None,
        kept=kept,
        why=why,
    )
    return Verdict(
        version=number,
        kept=kept,
        why=why,
        current_version=number if kept else based_on,
        held_out_before=before,
        held_out_after=after,
        evaluation_after=evaluations.averages(db, "evaluation").get(number),
    )


def end(
    db: Connection,
    row: RowMapping,
    stage: str,
    *,
    problem: str | None = None,
    stopped_by: str | None = None,
) -> None:
    """Close a round, and roll back a version that never got its verdict."""
    changes: dict[str, Any] = {}
    if row["version"] and row["kept"] is None:
        configurations.settle(db, row["version"], kept=False)
        why = (
            "The round was stopped before its verdict."
            if stage == "stopped"
            else "The improver finished without evaluating it."
        )
        changes = {"kept": False, "why": why}
    left_open = (runs.c.round_id == row["round_id"]) & (runs.c.status == "running")
    db.execute(update(runs).where(left_open).values(status="stopped"))
    save(
        db,
        row["round_id"],
        stage=stage,
        proposal=None,
        ended_at=now(),
        problem=problem,
        stopped_by=stopped_by,
        **changes,
    )


def finish(db: Connection, round_id: int, problem: str | None) -> None:
    """Close a round that the improver is done with, or that a problem stopped."""
    row = find(db, round_id)
    if row["stage"] not in OVER:
        end(db, row, "stopped" if problem else "finished", problem=problem)


def stop(db: Connection, round_id: int, handler: Handler) -> None:
    """Stop a round for a handler, whatever it is doing."""
    end(db, find_open(db, round_id), "stopped", stopped_by=handler.handler_id)


def stop_working(db: Connection) -> None:
    """Stop a round that the agent's service left partway. A waiting one carries on."""
    idle = (*OVER, *WAITING.values())
    query = select(rounds).where(rounds.c.stage.not_in(idle)).with_for_update()
    for row in db.execute(query).mappings().all():
        problem = "The agent's service stopped while the round was working."
        end(db, row, "stopped", problem=problem)
