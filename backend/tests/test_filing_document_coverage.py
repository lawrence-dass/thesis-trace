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
async def test_dry_run_reports_coverage_and_names_missing_accessions(db_session, monkeypatch, capsys):
    await _issuer(db_session, "0000021344", "KO", KO_2025, "0000021344-19-000014")
    await db_session.commit()
    mod = _snapshot_module()
    _borrow(monkeypatch, db_session)
    monkeypatch.setattr(mod, "load_snapshot", lambda: {"0000021344": {KO_2025: FilingDocument("ko-20251231.htm", True)}})
    assert await mod.run([]) == 0
    output = capsys.readouterr().out
    assert "annual=" in output and "inline true=" in output
    assert "MISSING 0000021344-19-000014" in output
    assert "form=10-K annual=2 document=1 inline true=1 false=0 unknown=1" in output
