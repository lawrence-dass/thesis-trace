"""Ops 18a: every filing knows its main document.

Expected values are literals. The KO and BCE values are the ones EDGAR's submissions
JSON gave on 2026-12-05 (backend/ingestion/snapshots/filing_documents.json).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.models import Filing, Issuer
from ingestion import edgar
from ingestion.submissions import FilingDocument, parse_submissions
from pipeline.run import _filing_documents_for
from raw_store.repository import apply_filing_documents
from tests.conftest import requires_db

KO_2025 = "0001628280-26-010047"
KO_2018 = "0000021344-19-000014"

# EDGAR's real shape: the main JSON's columnar block sits under filings.recent, and an
# older-filings page carries the same columns at its top level.
MAIN = {
    "cik": "21344",
    "filings": {
        "recent": {
            "accessionNumber": [KO_2025, "0000021344-26-000005"],
            "form": ["10-K", "8-K"],
            "primaryDocument": ["ko-20251231.htm", ""],
            "isInlineXBRL": [1, 0],
        },
        "files": [{"name": "CIK0000021344-submissions-001.json"}],
    },
}
PAGE = {
    "accessionNumber": [KO_2018],
    "form": ["10-K"],
    "primaryDocument": ["a2018123110-k.htm"],
    "isInlineXBRL": [0],
}


def test_parser_reads_recent_and_every_older_page():
    docs = parse_submissions([MAIN, PAGE])
    assert docs == {
        KO_2025: FilingDocument("ko-20251231.htm", True),
        "0000021344-26-000005": FilingDocument(None, False),  # blank document -> unknown
        KO_2018: FilingDocument("a2018123110-k.htm", False),  # only on the older page
    }


def test_parser_missing_flag_is_unknown_not_false():
    docs = parse_submissions([{"accessionNumber": ["x"], "primaryDocument": ["a.htm"]}])
    assert docs == {"x": FilingDocument("a.htm", None)}
    # Present but null or unexpected is also unknown: never read as "not Inline XBRL".
    docs = parse_submissions([{"accessionNumber": ["y", "z"], "primaryDocument": ["b.htm", "c.htm"],
                               "isInlineXBRL": [None, "yes"]}])
    assert docs == {"y": FilingDocument("b.htm", None), "z": FilingDocument("c.htm", None)}


async def test_fetch_requests_main_json_then_each_named_page(monkeypatch):
    fetch = AsyncMock(side_effect=[MAIN, PAGE])
    monkeypatch.setattr(edgar, "_fetch_json", fetch)
    pages = await edgar.fetch_submissions("21344")
    assert pages == [MAIN, PAGE]
    assert [c.args[0] for c in fetch.call_args_list] == [
        "https://data.sec.gov/submissions/CIK0000021344.json",
        "https://data.sec.gov/submissions/CIK0000021344-submissions-001.json",
    ]


async def test_pipeline_fetch_failure_warns_and_returns_none(capsys):
    async def boom(cik):
        raise RuntimeError("503 from EDGAR")

    try:
        result = await _filing_documents_for("0000021344", "KO", fetch=boom)
    except RuntimeError as error:
        result = ("raised", str(error))
    assert result is None
    assert capsys.readouterr().out == "WARN KO: submissions fetch skipped: 503 from EDGAR\n"


async def test_pipeline_fetch_success_parses_every_page():
    async def ok(cik):
        return [MAIN, PAGE]

    docs = await _filing_documents_for("0000021344", "KO", fetch=ok)
    assert docs[KO_2018] == FilingDocument("a2018123110-k.htm", False)


async def _issuer(session, cik: str, ticker: str, *accessions: str) -> None:
    session.add(Issuer(cik=cik, ticker=ticker, name=f"Test {ticker}"))
    for accn in accessions:
        session.add(Filing(accession_number=accn, issuer_cik=cik, form_type="10-K",
                           filing_date=date(2026, 2, 20), fiscal_year=2025, fiscal_year_end=date(2025, 12, 31)))
    await session.flush()


async def _docs(session, cik: str) -> dict:
    rows = (await session.execute(select(Filing).where(Filing.issuer_cik == cik))).scalars().all()
    return {f.accession_number: (f.primary_document, f.is_inline_xbrl) for f in rows}


@requires_db
async def test_writer_fills_stored_filings_and_is_idempotent(db_session):
    await _issuer(db_session, "0000021344", "KO", KO_2025, KO_2018)
    docs = parse_submissions([MAIN, PAGE])
    first = await apply_filing_documents(db_session, "0000021344", docs)
    assert first == {"updated": 2, "unchanged": 0, "not_in_submissions": 0}
    assert await _docs(db_session, "0000021344") == {
        KO_2025: ("ko-20251231.htm", True),
        KO_2018: ("a2018123110-k.htm", False),
    }
    second = await apply_filing_documents(db_session, "0000021344", docs)
    assert second == {"updated": 0, "unchanged": 2, "not_in_submissions": 0}


@requires_db
async def test_writer_never_creates_a_filing(db_session):
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    counts = await apply_filing_documents(db_session, "0000021344", parse_submissions([MAIN, PAGE]))
    # MAIN also lists an 8-K and PAGE the 2018 10-K; neither is stored, so neither appears.
    assert counts == {"updated": 1, "unchanged": 0, "not_in_submissions": 0}
    assert set(await _docs(db_session, "0000021344")) == {KO_2025}


@requires_db
async def test_writer_never_touches_another_issuer(db_session):
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    await _issuer(db_session, "0000718940", "BCE", "0001193125-26-095004")
    # A payload for KO that (wrongly) lists BCE's accession must not write BCE's row.
    bad = {KO_2025: FilingDocument("ko-20251231.htm", True),
           "0001193125-26-095004": FilingDocument("wrong.htm", False)}
    await apply_filing_documents(db_session, "0000021344", bad)
    assert await _docs(db_session, "0000718940") == {"0001193125-26-095004": (None, None)}


@requires_db
async def test_writer_never_replaces_a_known_value_with_none(db_session):
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    await apply_filing_documents(db_session, "0000021344", {KO_2025: FilingDocument("ko-20251231.htm", True)})
    counts = await apply_filing_documents(db_session, "0000021344", {KO_2025: FilingDocument(None, None)})
    assert counts == {"updated": 0, "unchanged": 1, "not_in_submissions": 0}
    assert await _docs(db_session, "0000021344") == {KO_2025: ("ko-20251231.htm", True)}


@requires_db
async def test_writer_counts_a_stored_filing_absent_from_submissions(db_session):
    await _issuer(db_session, "0000021344", "KO", KO_2025, "0000021344-09-000001")
    counts = await apply_filing_documents(db_session, "0000021344", {KO_2025: FilingDocument("ko-20251231.htm", True)})
    assert counts == {"updated": 1, "unchanged": 0, "not_in_submissions": 1}


def _snapshot_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "filing_documents.py"
    spec = importlib.util.spec_from_file_location("filing_documents", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_snapshot_round_trips(tmp_path):
    mod = _snapshot_module()
    path = tmp_path / "snap.json"
    mod.write_snapshot({"0000021344": {KO_2025: FilingDocument("ko-20251231.htm", True)}}, "2026-12-05", path)
    assert json.loads(path.read_text())["issuers"] == {
        "0000021344": {KO_2025: {"primary_document": "ko-20251231.htm", "is_inline_xbrl": True}}
    }
    assert mod.load_snapshot(path) == {"0000021344": {KO_2025: FilingDocument("ko-20251231.htm", True)}}


def test_committed_snapshot_covers_every_stored_annual_filing():
    """The snapshot production applies: 211 filings for 14 issuers, none blank, with the
    three filings the citation mockup uses."""
    snap = _snapshot_module().load_snapshot()
    flat = {a: d for docs in snap.values() for a, d in docs.items()}
    assert (len(snap), len(flat)) == (14, 211)
    assert all(d.primary_document and d.is_inline_xbrl is not None for d in flat.values())
    assert flat[KO_2025] == FilingDocument("ko-20251231.htm", True)
    assert flat[KO_2018] == FilingDocument("a2018123110-k.htm", False)
    assert flat["0001193125-26-095004"] == FilingDocument("d86374d40f.htm", True)


@requires_db
async def test_run_issuer_writes_documents_in_the_same_run_and_none_leaves_them(db_session):
    from pipeline.run import run_issuer

    payload = json.loads((Path(__file__).parent / "fixtures" / "shop_company_facts.json").read_text())
    await run_issuer(db_session, payload, ticker="SHOP")
    accessions = sorted((await db_session.execute(select(Filing.accession_number))).scalars())
    assert accessions, "the fixture must create filings for this test to mean anything"
    docs = {a: FilingDocument(f"doc-{i}.htm", i % 2 == 0) for i, a in enumerate(accessions)}

    summary = await run_issuer(db_session, payload, ticker="SHOP", filing_documents=docs)
    assert summary["documents"] == {"updated": len(accessions), "unchanged": 0, "not_in_submissions": 0}
    stored = {f.accession_number: f.primary_document
              for f in (await db_session.execute(select(Filing))).scalars()}
    assert stored[accessions[0]] == "doc-0.htm"

    # A run whose submissions fetch failed passes None: the write is skipped entirely.
    summary = await run_issuer(db_session, payload, ticker="SHOP", filing_documents=None)
    assert summary["documents"] is None
    db_session.expire_all()
    first = (await db_session.execute(select(Filing).where(Filing.accession_number == accessions[0]))).scalar_one()
    assert (first.primary_document, first.is_inline_xbrl) == ("doc-0.htm", True)


@requires_db
async def test_cli_dry_run_writes_nothing_and_apply_writes_from_the_snapshot(db_session, monkeypatch):
    from contextlib import asynccontextmanager

    mod = _snapshot_module()
    await _issuer(db_session, "0000021344", "KO", KO_2025)
    await db_session.commit()

    @asynccontextmanager
    async def borrowed():
        yield db_session

    monkeypatch.setattr("app.db.get_sessionmaker", lambda: borrowed)
    monkeypatch.setattr(mod, "load_snapshot", lambda: {"0000021344": {KO_2025: FilingDocument("ko-20251231.htm", True)}})

    assert await mod.run([]) == 0
    db_session.expire_all()
    assert await _docs(db_session, "0000021344") == {KO_2025: (None, None)}

    assert await mod.run(["--apply"]) == 0
    db_session.expire_all()
    assert await _docs(db_session, "0000021344") == {KO_2025: ("ko-20251231.htm", True)}


@pytest.mark.parametrize("missing", ["primary_document", "is_inline_xbrl"])
def test_filing_model_has_the_columns(missing):
    assert missing in Filing.__table__.columns
