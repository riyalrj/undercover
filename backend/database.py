"""The SQLite database: the business's records, the claims and the agent's runs."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).parent.parent

TABLES = {
    "claims": """
        claim_id TEXT PRIMARY KEY,
        filed TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'waiting',
        thread_id TEXT,
        failures INTEGER NOT NULL DEFAULT 0,
        reason TEXT,
        policy_section TEXT,
        decision TEXT,
        payout REAL,
        decided_at TEXT,
        signed_off_by TEXT,
        signed_off_at TEXT,
        paid_amount REAL,
        paid_at TEXT""",
    "steps": """
        step_id INTEGER PRIMARY KEY,
        claim_id TEXT NOT NULL,
        title TEXT NOT NULL,
        detail TEXT NOT NULL,
        created_at TEXT NOT NULL""",
    "runs": """
        run_id INTEGER PRIMARY KEY,
        max_claims INTEGER NOT NULL,
        todos TEXT NOT NULL DEFAULT '[]',
        summary TEXT,
        started_at TEXT NOT NULL,
        finished_at TEXT""",
    "records": """
        kind TEXT NOT NULL,
        id TEXT NOT NULL,
        record TEXT NOT NULL,
        PRIMARY KEY (kind, id)""",
    "settings": "payout_approval_limit REAL NOT NULL",
}


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the database for reading."""
    path = os.getenv("DATABASE_PATH", str(ROOT / "undercover.db"))
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Open the database for writing: one writer at a time, and all or nothing."""
    with connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection


def is_empty() -> bool:
    """Say whether the database has no tables yet."""
    with connect() as db:
        return db.execute("SELECT 1 FROM sqlite_master").fetchone() is None
