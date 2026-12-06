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
async def test_blank_snapshot_document_cannot_erase_a_known_document(db_session, tmp_path):
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    await apply_filing_documents(db_session, "0000021344", {KO_2025: FilingDocument("known.htm", True)})
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps({"issuers": {"0000021344": {KO_2025: {"primary_document": "", "is_inline_xbrl": None}}}}))
    docs = _snapshot_module().load_snapshot(path)
    await apply_filing_documents(db_session, "0000021344", docs["0000021344"])
    assert await _docs(db_session, "0000021344") == {KO_2025: ("known.htm", True)}
