"""The database: the business's records, the claims and the agent's runs.

It is on Supabase when DATABASE_URL is set, and otherwise in a SQLite file.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from time import monotonic
from typing import Any

from sqlalchemy import (
    JSON,
    URL,
    Boolean,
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
    event,
    inspect,
    make_url,
)
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import DisconnectionError
from sqlalchemy.pool import ConnectionPoolEntry

ROOT = Path(__file__).parent.parent
SCHEMA = "undercover"
# Supabase's free plan allows 15 at once, across every process.
MAX_CONNECTIONS = 4
# With many claims at once, a request waits its turn for the database.
PATIENCE_SECONDS = 60
# A connection left idle for this long may have been closed at the other end.
IDLE_SECONDS = 30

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
    # The approval limit at the time of the decision, which later changes leave alone.
    Column("approval_limit", Float),
    Column("signed_off_by", String),
    Column("signed_off_at", String),
    Column("paid_amount", Float),
    Column("paid_at", String),
    # For an evaluation's copy of a claim: the evaluation, and the claim it copies.
    Column("evaluation_id", Integer),
    Column("copy_of", String),
)
held_out_claims = Table(
    "held_out_claims",
    tables,
    Column("claim_id", String, primary_key=True),
    Column("filed", JSON, nullable=False),
)
# The handlers' own decisions and reasons, which score an evaluation. No claim operation
# reads them.
answers = Table(
    "answers",
    tables,
    Column("claim_set", String, primary_key=True),
    Column("claim_id", String, primary_key=True),
    Column("tiny", Boolean, nullable=False),
    Column("decision", String, nullable=False),
    Column("payout", Float, nullable=False),
    Column("reason", String, nullable=False),
    Column("reference", String, nullable=False),
)
# The judge's grade for each claim it could grade in an evaluation.
grades = Table(
    "grades",
    tables,
    Column("claim_id", String, primary_key=True),
    Column("letter", String, nullable=False),
    Column("score", Float, nullable=False),
    # How likely it is that the agent gave the same grounds and the same section.
    Column("same_grounds", Float, nullable=False),
    Column("same_section", Float, nullable=False),
    Column("cost", Float, nullable=False),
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
work = Table(
    "work",
    tables,
    Column("work_id", Integer, primary_key=True),
    Column("claim_id", String, nullable=False),
    Column("run_id", Integer),
    Column("seconds", Float, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
    Column("started_at", String, nullable=False),
)
runs = Table(
    "runs",
    tables,
    Column("run_id", Integer, primary_key=True),
    Column("status", String, nullable=False, server_default="running"),
    # The labelled set, for an evaluation. A dispatch has none.
    Column("claim_set", String),
    Column("tiny", Boolean),
    Column("agents", Integer, nullable=False),
    # The round of the improver's that an evaluation belongs to, if any.
    Column("round_id", Integer),
    # The version of the configuration, and the model that worked the claims.
    Column("version", Integer, nullable=False),
    Column("model", String, nullable=False),
    Column("reasoning_effort", String, nullable=False),
    Column("started_at", String, nullable=False),
    Column("finished_at", String),
)
run_claims = Table(
    "run_claims",
    tables,
    Column("run_id", Integer, primary_key=True),
    Column("claim_id", String, primary_key=True),
    Column("place", Integer, nullable=False),
)
records = Table(
    "records",
    tables,
    Column("kind", String, primary_key=True),
    Column("id", String, primary_key=True),
    Column("record", JSON, nullable=False),
)
configurations = Table(
    "configurations",
    tables,
    Column("version", Integer, primary_key=True),
    Column("instructions", String, nullable=False),
    Column("model", String, nullable=False),
    Column("reasoning_effort", String, nullable=False),
    # The version it was made from. The first one has none.
    Column("based_on", Integer),
    Column("reason", String, nullable=False),
    Column("proposed_by", String, nullable=False),
    Column("approved_by", String),
    Column("created_at", String, nullable=False),
    # Whether our rule kept it, once it has been tested.
    Column("kept", Boolean),
)
# The improver's own instructions, which it can propose to improve as well.
recipes = Table(
    "recipes",
    tables,
    Column("version", Integer, primary_key=True),
    Column("recipe", String, nullable=False),
    Column("reason", String, nullable=False),
    Column("proposed_by", String, nullable=False),
    Column("approved_by", String),
    Column("created_at", String, nullable=False),
)
rounds = Table(
    "rounds",
    tables,
    Column("round_id", Integer, primary_key=True),
    Column("stage", String, nullable=False),
    # The improver's conversation.
    Column("thread_id", String, nullable=False),
    Column("recipe_version", Integer, nullable=False),
    # The settings and the models allowed when the round started.
    Column("settings", JSON, nullable=False),
    # The version it set out to improve, and the one it tried.
    Column("based_on", Integer, nullable=False),
    Column("version", Integer),
    # What waits for a handler.
    Column("proposal", JSON(none_as_null=True)),
    Column("held_out_before", JSON(none_as_null=True)),
    Column("held_out_after", JSON(none_as_null=True)),
    Column("kept", Boolean),
    Column("why", String),
    Column("started_by", String, nullable=False),
    Column("started_at", String, nullable=False),
    Column("stopped_by", String),
    Column("ended_at", String),
    # What went wrong, if something did.
    Column("problem", String),
)
reviews = Table(
    "reviews",
    tables,
    Column("review_id", Integer, primary_key=True),
    Column("round_id", Integer, nullable=False),
    Column("proposal", JSON, nullable=False),
    Column("decision", String, nullable=False),
    Column("reason", String, nullable=False),
    Column("reviewed_by", String, nullable=False),
    Column("reviewed_at", String, nullable=False),
)
# Each of the improver's model calls.
round_work = Table(
    "round_work",
    tables,
    Column("work_id", Integer, primary_key=True),
    Column("round_id", Integer, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
)
settings = Table(
    "settings",
    tables,
    Column("change_id", Integer, primary_key=True),
    Column("settings", JSON, nullable=False),
    Column("changed_by", String),
    Column("changed_at", String, nullable=False),
)


def now() -> str:
    """Return the time in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def address() -> URL:
    """Return the address of the database this process uses."""
    if supabase := os.getenv("DATABASE_URL"):
        return make_url(supabase).set(drivername="postgresql+psycopg")
    path = os.getenv("DATABASE_PATH", str(ROOT / "undercover.db"))
    return URL.create("sqlite", database=path)


def check_idle_connections(engine: Engine) -> None:
    """Check a connection that has been idle before it is used, and replace a dead one.

    SQLAlchemy's pool_pre_ping checks before every use, and each check takes as long
    as a query.
    """

    @event.listens_for(engine, "checkin")
    def note_the_time(_: DBAPIConnection, entry: ConnectionPoolEntry) -> None:
        entry.info["last_used"] = monotonic()

    @event.listens_for(engine, "checkout")
    def check(connection: DBAPIConnection, entry: ConnectionPoolEntry, _: Any) -> None:
        last_used = entry.info.get("last_used")
        if last_used is not None and monotonic() - last_used > IDLE_SECONDS:
            try:
                engine.dialect.do_ping(connection)
            except engine.dialect.loaded_dbapi.Error as error:
                raise DisconnectionError from error


@lru_cache(maxsize=1)
def engine_for(url: URL) -> Engine:
    """Return the engine for a database, with its connections kept open on Supabase."""
    if url.get_backend_name() == "sqlite":
        patience = {"timeout": PATIENCE_SECONDS}
        return create_engine(url, poolclass=NullPool, connect_args=patience)
    engine = create_engine(
        url,
        pool_size=MAX_CONNECTIONS,
        max_overflow=0,
        pool_timeout=PATIENCE_SECONDS,
        # Preparing a statement costs a trip, and a reseed would make it out of date.
        connect_args={
            "options": f"-c search_path={SCHEMA}",
            "prepare_threshold": None,
        },
    )
    check_idle_connections(engine)
    return engine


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
