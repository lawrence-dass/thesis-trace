"""Ops 27 (#213): the shared engine's pool leaves room for a deploy.

Supabase's session pooler allows 15 connections in total. SQLAlchemy's default
pool (5 + 10 overflow) let one API process take all of them, and a deploy's
migration then failed with EMAXCONNSESSION. Expected values are literals, read
off the engine SQLAlchemy actually built, not off the module's constants.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import db


@pytest.fixture
def fresh_engine(monkeypatch):
    # Never read the process env or a developer's .env: the URL is pinned here.
    # create_async_engine does not connect, so no database is needed.
    monkeypatch.setattr(
        db,
        "get_settings",
        lambda: SimpleNamespace(database_url="postgresql+asyncpg://u:p@localhost:5432/none"),
    )
    monkeypatch.setattr(db, "_engine", None)
    monkeypatch.setattr(db, "_sessionmaker", None)
    engine = db.get_engine()
    yield engine
    engine.sync_engine.dispose()


def test_pool_holds_at_most_five_connections(fresh_engine):
    pool = fresh_engine.sync_engine.pool
    assert pool.size() == 3
    assert pool._max_overflow == 2


def test_pool_still_pings_before_use(fresh_engine):
    assert fresh_engine.sync_engine.pool._pre_ping is True


def test_no_engine_without_a_database_url(monkeypatch):
    monkeypatch.setattr(db, "get_settings", lambda: SimpleNamespace(database_url=None))
    monkeypatch.setattr(db, "_engine", None)
    monkeypatch.setattr(db, "_sessionmaker", None)
    assert db.get_engine() is None
