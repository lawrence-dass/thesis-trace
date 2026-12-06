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
async def test_empty_backfill_fails_with_a_named_verdict(db_session, monkeypatch, capsys):
    mod = _snapshot_module()
    _borrow(monkeypatch, db_session)
    monkeypatch.setattr(mod, "load_snapshot", lambda: {})
    assert await mod.run([]) == 1
    assert "FAIL" in capsys.readouterr().out
