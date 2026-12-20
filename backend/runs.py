"""The agent's runs over the claims: a dispatch over the queue, or an evaluation."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, func, insert, select, update

from backend import configurations
from backend.database import claims, now, run_claims, runs, work
from backend.models import Dispatch, HeldPayout, RunClaim, StartDispatch, Summary


def record(db: Connection, version: RowMapping, **settings: Any) -> int:
    """Start the record of a run on a version, and return its id."""
    new = insert(runs).values(
        started_at=now(),
        version=version["version"],
        **configurations.model_for(version),
        **settings,
    )
    return db.execute(new.returning(runs.c.run_id)).scalar_one()


def add_claims(db: Connection, run_id: int, claim_ids: Sequence[str]) -> None:
    """Add the claims that a run will work, in order."""
    if claim_ids:
        places = [
            {"run_id": run_id, "claim_id": claim_id, "place": place}
            for place, claim_id in enumerate(claim_ids)
        ]
        db.execute(insert(run_claims).values(places))


def record_dispatch(db: Connection, new: StartDispatch) -> int:
    """Start a dispatch over every claim left in progress and every waiting one."""
    started = claims.c.status == "in_progress"
    to_work = db.execute(
        select(claims.c.claim_id)
        .where(claims.c.copy_of.is_(None))
        .where(started | (claims.c.status == "waiting"))
        .order_by(
            started.desc(),
            claims.c.filed["submitted_on"].as_string(),
            claims.c.claim_id,
        )
    )
    run_id = record(db, configurations.current(db), **new.model_dump())
    add_claims(db, run_id, to_work.scalars().all())
    return run_id


# What each run spent on each claim.
SPENT = (
    select(
        work.c.run_id,
        work.c.claim_id,
        func.min(work.c.started_at).label("started_at"),
        func.sum(work.c.seconds).label("seconds"),
        func.sum(work.c.cost).label("cost"),
    )
    .group_by(work.c.run_id, work.c.claim_id)
    .subquery()
)


def list_claims(db: Connection, run_id: int) -> list[RunClaim]:
    """Return a run's claims in order, each with what the run spent on it."""
    rows = db.execute(
        select(claims, SPENT)
        .join(run_claims, run_claims.c.claim_id == claims.c.claim_id)
        .outerjoin(
            SPENT,
            (SPENT.c.run_id == run_id) & (SPENT.c.claim_id == claims.c.claim_id),
        )
        .where(run_claims.c.run_id == run_id)
        .order_by(run_claims.c.place)
    ).mappings()
    return [RunClaim.model_validate({**row["filed"], **row}) for row in rows]


def left_behind(db: Connection) -> list[str]:
    """Return the threads of the evaluations' copies that are left in progress, once.

    Nobody carries on with those, so the agent can clear what it saved for them.
    """
    left = (
        claims.c.copy_of.is_not(None)
        & (claims.c.status == "in_progress")
        & claims.c.thread_id.is_not(None)
    )
    threads = db.execute(select(claims.c.thread_id).where(left)).scalars().all()
    db.execute(update(claims).where(left).values(thread_id=None))
    return list(threads)


def finish(db: Connection, run_id: int) -> list[str]:
    """Record that a run is over, and return the threads to clear.

    One that its round has stopped stays stopped.
    """
    found = select(runs.c.status).where(runs.c.run_id == run_id)
    status = db.execute(found).scalar_one_or_none()
    if status is None:
        raise HTTPException(404, f"There is no run {run_id}.")
    if status == "running":
        change = update(runs).where(runs.c.run_id == run_id)
        db.execute(change.values(status="finished", finished_at=now()))
    return left_behind(db)


def stop_if_cut_short(db: Connection, run_id: int) -> None:
    """Mark a round's evaluation as stopped if some of its claims never started."""
    waiting = select(claims.c.claim_id).where(
        claims.c.evaluation_id == run_id, claims.c.status == "waiting"
    )
    change = update(runs).where(
        runs.c.run_id == run_id,
        runs.c.round_id.is_not(None),
        runs.c.status == "running",
        waiting.exists(),
    )
    db.execute(change.values(status="stopped"))


def stop(db: Connection) -> list[str]:
    """Mark any run that is still open as stopped, and return the threads to clear."""
    db.execute(update(runs).where(runs.c.status == "running").values(status="stopped"))
    return left_behind(db)


def length(run: dict[str, Any]) -> float | None:
    """Return how long a finished run took, in seconds."""
    if not run["finished_at"]:
        return None
    started, finished = (
        datetime.fromisoformat(run[name]) for name in ("started_at", "finished_at")
    )
    return (finished - started).total_seconds()


def summarize(worked: list[RunClaim]) -> Summary:
    """Sum up how a run's claims stand."""

    def decided(decision: str) -> int:
        return sum(claim.decision == decision for claim in worked)

    def left(status: str) -> list[str]:
        return [claim.claim_id for claim in worked if claim.status == status]

    return Summary(
        approved=decided("approve"),
        declined=decided("decline"),
        referred=decided("refer"),
        awaiting_sign_off=[
            HeldPayout(claim_id=claim.claim_id, payout=claim.payout or 0)
            for claim in worked
            if claim.status == "awaiting_sign_off"
        ],
        needs_handler=left("needs_handler"),
        in_progress=left("in_progress"),
    )


def latest_dispatch(db: Connection) -> Dispatch | None:
    """Return the dispatch that started last, if there has been one."""
    dispatches = select(runs).where(runs.c.claim_set.is_(None))
    query = dispatches.order_by(runs.c.run_id.desc()).limit(1)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        return None
    run = dict(row)
    worked = list_claims(db, run["run_id"])
    return Dispatch(
        **run,
        claims=worked,
        cost=sum(claim.cost for claim in worked),
        seconds=length(run),
        summary=None if run["status"] == "running" else summarize(worked),
    )
