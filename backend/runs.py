"""The agent's runs over the queue, each with its to-do list and summary."""

import json
import sqlite3

from fastapi import HTTPException

from backend.claims import now
from backend.models import Run, Todo


def to_run(row: sqlite3.Row) -> Run:
    """Build a run from its row."""
    return Run.model_validate({**dict(row), "todos": json.loads(row["todos"])})


def latest(db: sqlite3.Connection) -> Run | None:
    """Return the run that started last, if there has been one."""
    row = db.execute("SELECT * FROM runs ORDER BY run_id DESC LIMIT 1").fetchone()
    return to_run(row) if row else None


def get(db: sqlite3.Connection, run_id: int) -> Run:
    """Return a run, or a 404 if there isn't one."""
    row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"There is no run {run_id}.")
    return to_run(row)


def start(db: sqlite3.Connection, max_claims: int) -> Run:
    """Start a run that works up to a number of claims."""
    [row] = db.execute(
        "INSERT INTO runs (max_claims, started_at) VALUES (?, ?) RETURNING *",
        (max_claims, now()),
    ).fetchall()
    return to_run(row)


def write_todos(db: sqlite3.Connection, run_id: int, todos: list[Todo]) -> Run:
    """Replace a run's to-do list."""
    rows = json.dumps([todo.model_dump() for todo in todos])
    db.execute("UPDATE runs SET todos = ? WHERE run_id = ?", (rows, run_id))
    return get(db, run_id)


def finish(db: sqlite3.Connection, run_id: int, summary: str) -> Run:
    """Finish a run with its summary."""
    db.execute(
        "UPDATE runs SET summary = ?, finished_at = ? WHERE run_id = ?",
        (summary, now(), run_id),
    )
    return get(db, run_id)
