"""The database: the business's records, the claims and the agent's runs.

It is on Supabase when DATABASE_URL is set, and otherwise in a SQLite file.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import (
    JSON,
    URL,
    Column,
    Connection,
    Engine,
    Float,
    Integer,
    MetaData,
    NullPool,
    String,
    Table,
    create_engine,
    inspect,
    make_url,
)

ROOT = Path(__file__).parent.parent
SCHEMA = "undercover"
# Supabase's free plan allows 15 at once, across every process.
MAX_CONNECTIONS = 4

tables = MetaData()

claims = Table(
    "claims",
    tables,
    Column("claim_id", String, primary_key=True),
    Column("filed", JSON, nullable=False),
    Column("status", String, nullable=False, server_default="waiting"),
    Column("thread_id", String),
    Column("failures", Integer, nullable=False, server_default="0"),
    Column("reason", String),
    Column("policy_section", String),
    Column("decision", String),
    Column("payout", Float),
    Column("decided_at", String),
    Column("signed_off_by", String),
    Column("signed_off_at", String),
    Column("paid_amount", Float),
    Column("paid_at", String),
)
steps = Table(
    "steps",
    tables,
    Column("step_id", Integer, primary_key=True),
    Column("claim_id", String, nullable=False),
    Column("title", String, nullable=False),
    Column("detail", String, nullable=False),
    Column("created_at", String, nullable=False),
)
runs = Table(
    "runs",
    tables,
    Column("run_id", Integer, primary_key=True),
    Column("max_claims", Integer, nullable=False),
    Column("todos", JSON, nullable=False, server_default="[]"),
    Column("summary", String),
    Column("started_at", String, nullable=False),
    Column("finished_at", String),
)
records = Table(
    "records",
    tables,
    Column("kind", String, primary_key=True),
    Column("id", String, primary_key=True),
    Column("record", JSON, nullable=False),
)
settings = Table(
    "settings", tables, Column("payout_approval_limit", Float, nullable=False)
)


def address() -> URL:
    """Return the address of the database this process uses."""
    if supabase := os.getenv("DATABASE_URL"):
        return make_url(supabase).set(drivername="postgresql+psycopg")
    path = os.getenv("DATABASE_PATH", str(ROOT / "undercover.db"))
    return URL.create("sqlite", database=path)


@lru_cache(maxsize=1)
def engine_for(url: URL) -> Engine:
    """Return the engine for a database, with its connections kept open on Supabase."""
    if url.get_backend_name() == "sqlite":
        return create_engine(url, poolclass=NullPool)
    return create_engine(
        url,
        pool_size=MAX_CONNECTIONS,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args={"options": f"-c search_path={SCHEMA}"},
    )


def engine() -> Engine:
    """Return the engine for the database this process uses."""
    return engine_for(address())


@contextmanager
def connect() -> Iterator[Connection]:
    """Open the database for reading, or for a change that is one statement."""
    with engine().connect() as db:
        yield db.execution_options(isolation_level="AUTOCOMMIT")


@contextmanager
def transaction() -> Iterator[Connection]:
    """Open the database for a change that is saved as a whole or not at all."""
    with engine().begin() as db:
        if db.dialect.name == "sqlite":
            # SQLite lets in one writer at a time. Postgres locks the claim instead.
            db.exec_driver_sql("BEGIN IMMEDIATE")
        yield db


def is_empty() -> bool:
    """Say whether the database has none of our tables yet."""
    return not inspect(engine()).has_table("claims")
