"""Which services the backend uses. None of these tests connects to one."""

import pytest
from sqlalchemy import QueuePool, create_engine, event

from backend import agent_service, database
from backend.database import connect, engine

# Kept from before the tests put a stand-in in its place.
agent_client = agent_service.client


class Reached(Exception):
    """The backend tried to connect."""


def test_sqlite_without_a_database_url(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    for empty in (False, True):
        if empty:
            monkeypatch.setenv("DATABASE_URL", "")
        assert engine().dialect.name == "sqlite"
        assert engine().url.database == str(tmp_path / "test.db")


def test_supabase_with_one(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone:secret@test:5432/postgres")
    assert engine().dialect.name == "postgresql"
    pool = engine().pool
    assert isinstance(pool, QueuePool)
    assert (pool.size(), pool._max_overflow) == (4, 0)

    settings = {}

    @event.listens_for(engine(), "do_connect")
    def stop(dialect, record, arguments, options):
        settings.update(options)
        raise Reached

    with pytest.raises(Reached), connect():
        pass
    assert settings["host"] == "test"
    assert settings["options"] == "-c search_path=undercover"


@pytest.mark.parametrize(("idle", "replaced"), [(-1, True), (30, False)])
def test_a_connection_that_died_while_idle_is_replaced(monkeypatch, idle, replaced):
    monkeypatch.setattr(database, "IDLE_SECONDS", idle)
    engine = create_engine("sqlite://", poolclass=QueuePool, pool_size=1)
    database.check_idle_connections(engine)
    with engine.connect() as db:
        first = db.connection.driver_connection
        assert first is not None
    first.close()
    with engine.connect() as db:
        assert (db.connection.driver_connection is not first) == replaced


def test_where_the_agents_service_is(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_AGENT", raising=False)
    assert agent_client().base_url == "http://127.0.0.1:8002"
    monkeypatch.setenv("UNDERCOVER_AGENT", "http://127.0.0.1:8003")
    assert agent_client().base_url == "http://127.0.0.1:8003"
