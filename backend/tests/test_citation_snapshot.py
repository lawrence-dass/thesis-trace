"""Citation cache generations and an actual inter-query commit on the test DB only."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api import citations, snapshot
from api.deps import get_session
from app.main import app
from app.models import Base, CanonicalFact, Filing, Issuer, RawFact
from canonicalization.mappings.engine import MAPPING_VERSION
from tests.conftest import TEST_DB_URL, requires_db

CIK = "0000021344"
ACCESSION = "0001628280-26-010047"
FACT_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
OTHER_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")


def _fact(*, identifier=FACT_ID, version=MAPPING_VERSION, value="100"):
    return CanonicalFact(
        id=identifier, issuer_cik=CIK, accession_number=ACCESSION,
        canonical_concept="net_income", fiscal_year=2025, period_end=date(2025, 12, 31),
        value=Decimal(value), unit="USD", mapping_version=version,
    )


@pytest_asyncio.fixture
async def snapshot_app():
    # This is the same explicitly guarded throwaway database used by make test.
    # Never fall back to the application's development DATABASE_URL.
    engine = create_async_engine(TEST_DB_URL)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with sm() as session:
        session.add(Issuer(cik=CIK, ticker="KO", name="Coca-Cola"))
        await session.flush()
        session.add(Filing(
            accession_number=ACCESSION, issuer_cik=CIK, form_type="10-K",
            filing_date=date(2026, 2, 20), fiscal_year=2025, fiscal_year_end=date(2025, 12, 31),
        ))
        await session.flush()
        session.add(_fact())
        await session.commit()

    async def _override():
        async with sm() as session:
            yield session

    # Keep the actual snapshot dependency in the request path. Only replace the
    # base session factory so all endpoint code reads the throwaway database.
    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, sm
    finally:
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@requires_db
async def test_company_endpoints_share_a_read_only_repeatable_generation(snapshot_app, monkeypatch):
    client, _ = snapshot_app
    original = snapshot.canonical_generation
    observed = []

    async def inspect(session, cik):
        isolation = (await session.execute(text("SHOW transaction_isolation"))).scalar_one()
        read_only = (await session.execute(text("SHOW transaction_read_only"))).scalar_one()
        observed.append((isolation, read_only))
        return await original(session, cik)

    monkeypatch.setattr("api.routes.canonical_generation", inspect)
    generations = []
    for endpoint in ("overview", "changes", "citations"):
        response = await client.get(f"/api/companies/KO/{endpoint}")
        assert response.status_code == 200
        generations.append(response.json()["generation"])
    assert len(generations[0]) == 32
    assert int(generations[0], 16) >= 0
    assert generations == [generations[0]] * 3
    assert observed == [("repeatable read", "on")] * 3


@requires_db
async def test_generation_includes_history_outside_current_mapping(snapshot_app):
    client, sm = snapshot_app
    before = (await client.get("/api/companies/KO/citations")).json()
    async with sm() as writer:
        writer.add(_fact(identifier=OTHER_ID, version="concepts_v1", value="50"))
        await writer.commit()
    after = (await client.get("/api/companies/KO/citations")).json()
    # Current value did not move, but history now proves it cannot be safely
    # repeated beside an arbitrary older run; its cached guard must expire too.
    assert before["facts"][0]["value"] == after["facts"][0]["value"] == "100.000000"
    assert before["facts"][0]["restated"] is False
    assert after["facts"][0]["restated"] is True
    assert before["generation"] != after["generation"]
    assert (await client.get("/api/companies/KO/overview")).json()["generation"] == after["generation"]
    assert (await client.get("/api/companies/KO/changes")).json()["generation"] == after["generation"]


@requires_db
async def test_generation_tracks_filed_tag_and_document_refreshes(snapshot_app):
    client, sm = snapshot_app
    async with sm() as writer:
        raw = RawFact(
            accession_number=ACCESSION, taxonomy="us-gaap", concept="NetIncomeLoss",
            unit="USD", value=Decimal("100"), source="company_facts", content_hash="snapshot-fixture",
        )
        writer.add(raw)
        await writer.flush()
        fact = await writer.get(CanonicalFact, FACT_ID)
        fact.selected_from_raw_fact_id = raw.id
        await writer.commit()
    before = (await client.get("/api/companies/KO/citations")).json()
    async with sm() as writer:
        raw = (await writer.execute(select(RawFact))).scalar_one()
        raw.concept = "ProfitLoss"
        await writer.commit()
    retagged = (await client.get("/api/companies/KO/citations")).json()
    assert before["generation"] != retagged["generation"]
    assert retagged["facts"][0]["source_tag"] == "us-gaap:ProfitLoss"
    async with sm() as writer:
        filing = await writer.get(Filing, ACCESSION)
        filing.primary_document = "ko-20251231.htm"
        filing.is_inline_xbrl = True
        await writer.commit()
    document = (await client.get("/api/companies/KO/citations")).json()
    assert document["generation"] != retagged["generation"]
    assert (await client.get("/api/companies/KO/overview")).json()["generation"] == document["generation"]


@requires_db
async def test_commit_between_restated_and_current_queries_cannot_mix_snapshots(snapshot_app, monkeypatch):
    client, sm = snapshot_app
    original = citations._restated_keys
    committed = False

    async def commit_after_history(session, cik):
        nonlocal committed
        keys = await original(session, cik)
        if not committed:
            committed = True
            async with sm() as writer:
                old = (await writer.execute(select(CanonicalFact).where(CanonicalFact.id == FACT_ID))).scalar_one()
                old.superseded = True
                await writer.flush()
                writer.add(_fact(identifier=OTHER_ID, value="200"))
                await writer.commit()
        return keys

    monkeypatch.setattr(citations, "_restated_keys", commit_after_history)
    during = (await client.get("/api/companies/KO/citations")).json()
    after = (await client.get("/api/companies/KO/citations")).json()
    # READ COMMITTED returns 200 with False here: the exact unsafe response.
    # REPEATABLE READ keeps the first request wholly before the writer's commit.
    assert during["facts"][0]["value"] == "100.000000"
    assert during["facts"][0]["restated"] is False
    assert after["facts"][0]["value"] == "200.000000"
    assert after["facts"][0]["restated"] is True
    assert during["generation"] != after["generation"]
