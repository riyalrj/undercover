"""Which database the backend uses. None of these tests connects to Postgres."""

import pytest
from sqlalchemy import QueuePool, event

from backend.database import connect, engine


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
