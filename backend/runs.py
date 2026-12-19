"""The agent's runs over the claims, with what each one took and how it went."""

from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, func, insert, select, update

from backend.claims import now
from backend.database import claims, run_claims, runs, work
from backend.models import Dispatch, HeldPayout, NewDispatch, RunClaim, Summary


def record(db: Connection, claim_ids: list[str], **settings: Any) -> int:
    """Start the record of a run over these claims, and return its id."""
    new = insert(runs).values(started_at=now(), **settings).returning(runs.c.run_id)
    run_id = db.execute(new).scalar_one()
    if claim_ids:
        places = [
            {"run_id": run_id, "claim_id": claim_id, "place": place}
            for place, claim_id in enumerate(claim_ids)
        ]
        db.execute(insert(run_claims).values(places))
    return run_id


def record_dispatch(db: Connection, new: NewDispatch) -> int:
    """Start a dispatch over every claim left in progress and every waiting one."""
    started = claims.c.status == "in_progress"
    to_work = db.execute(
        select(claims.c.claim_id)
        .where(started | (claims.c.status == "waiting"))
        .order_by(
            started.desc(),
            claims.c.filed["submitted_on"].as_string(),
            claims.c.claim_id,
        )
    )
    return record(db, list(to_work.scalars()), **new.model_dump())


def list_claims(db: Connection, run_id: int) -> list[RunClaim]:
    """Return a run's claims in order, each with what the run spent on it."""
    spent = (
        select(
            work.c.claim_id,
            func.min(work.c.started_at).label("started_at"),
            func.sum(work.c.seconds).label("seconds"),
            func.sum(work.c.cost).label("cost"),
        )
        .where(work.c.run_id == run_id)
        .group_by(work.c.claim_id)
        .subquery()
    )
    rows = db.execute(
        select(claims, spent)
        .join(run_claims, run_claims.c.claim_id == claims.c.claim_id)
        .outerjoin(spent, spent.c.claim_id == claims.c.claim_id)
        .where(run_claims.c.run_id == run_id)
        .order_by(run_claims.c.place)
    ).mappings()
    return [RunClaim.model_validate({**row["filed"], **row}) for row in rows]


def finish(db: Connection, run_id: int) -> None:
    """Record that a run has worked all its claims."""
    change = update(runs).where(runs.c.run_id == run_id)
    done = db.execute(change.values(status="finished", finished_at=now()))
    if not done.rowcount:
        raise HTTPException(404, f"There is no run {run_id}.")


def stop(db: Connection) -> None:
    """Mark any run that is still open as stopped."""
    left = runs.c.status == "running"
    db.execute(update(runs).where(left).values(status="stopped"))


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
    query = select(runs).order_by(runs.c.run_id.desc()).limit(1)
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
