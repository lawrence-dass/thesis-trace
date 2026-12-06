"""Independent negative controls for the filing-document backfill."""
from contextlib import asynccontextmanager
import json

import pytest
from sqlalchemy import event

from ingestion.submissions import FilingDocument
from raw_store.repository import apply_filing_documents
from tests.conftest import requires_db
from tests.test_filing_documents import KO_2025, _issuer, _docs, _snapshot_module


def _borrow(monkeypatch, session):
    @asynccontextmanager
    async def borrowed():
        yield session
    monkeypatch.setattr("app.db.get_sessionmaker", lambda: borrowed)


@requires_db
async def test_dry_run_executes_no_database_writes(db_session, monkeypatch):
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    await db_session.commit()
    mod = _snapshot_module()
    _borrow(monkeypatch, db_session)
    monkeypatch.setattr(mod, "load_snapshot", lambda: {"0000021344": {KO_2025: FilingDocument("ko-20251231.htm", True)}})
    statements = []
    def capture(_conn, _cursor, statement, *_args):
        statements.append(statement.lstrip().split()[0].upper())
    event.listen(db_session.bind.sync_engine, "before_cursor_execute", capture)
    try:
        assert await mod.run([]) == 0
    finally:
        event.remove(db_session.bind.sync_engine, "before_cursor_execute", capture)
    assert not set(statements) & {"UPDATE", "INSERT", "DELETE"}, statements
