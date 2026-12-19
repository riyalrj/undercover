"""The agent's runs over the queue, each with its to-do list and summary."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, insert, select, update

from backend.claims import now
from backend.database import runs
from backend.models import Run, Todo


def latest(db: Connection) -> Run | None:
    """Return the run that started last, if there has been one."""
    query = select(runs).order_by(runs.c.run_id.desc()).limit(1)
    row = db.execute(query).mappings().one_or_none()
    return Run.model_validate(dict(row)) if row else None


def start(db: Connection, max_claims: int) -> Run:
    """Start a run that works up to a number of claims."""
    new = insert(runs).values(max_claims=max_claims, started_at=now())
    return Run.model_validate(dict(db.execute(new.returning(runs)).mappings().one()))


def save(db: Connection, run_id: int, **changes: Any) -> Run:
    """Save how a run is going and return it, or a 404 if there isn't one."""
    change = update(runs).where(runs.c.run_id == run_id).values(**changes)
    row = db.execute(change.returning(runs)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"There is no run {run_id}.")
    return Run.model_validate(dict(row))


def write_todos(db: Connection, run_id: int, todos: list[Todo]) -> Run:
    """Replace a run's to-do list."""
    return save(db, run_id, todos=[todo.model_dump() for todo in todos])


def finish(db: Connection, run_id: int, summary: str) -> Run:
    """Finish a run with its summary."""
    return save(db, run_id, summary=summary, finished_at=now())
