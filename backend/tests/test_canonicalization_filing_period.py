"""Ops 32: "originally filed" compares a figure's year with the period its filing
actually reports, never with EDGAR's `fy` label.

Both cases are live shapes (Ops 32 T1, 2026-12-07):
- NVDA: the original 10-K for the year ending 2014-01-26 is labelled fy 2013, so it was
  not recognised as FY2014's original and two later comparatives tied.
- SHOP: the FY2023 40-F is labelled fy 2022, so it tied with the real FY2022 original.
Here they are rebuilt on the SHOP fixture (FY2023 and FY2024 10-Ks, no comparatives).
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.models import CanonicalFact, Filing, RawFact
from canonicalization.canonicalize import canonicalize_issuer
from canonicalization.mappings import seed_concept_mappings
from ingestion.company_facts import parse_company_facts
from raw_store.repository import persist_company_facts
from tests.conftest import requires_db

FIXTURE = Path(__file__).parent / "fixtures" / "shop_company_facts.json"
FY2024_10K = "0001594805-25-000010"  # filed 2025-02-11, statements end 2024-12-31
LATER_10K = "0001594805-26-000010"


async def _ingest(db_session) -> str:
    parsed = parse_company_facts(json.loads(FIXTURE.read_text()))
    await persist_company_facts(db_session, parsed, ticker="SHOP")
    await seed_concept_mappings(db_session)
    return parsed.cik


def _fact(accession: str, concept: str, value: int, end: date, start: date | None = None) -> RawFact:
    return RawFact(
        accession_number=accession,
        taxonomy="us-gaap",
        concept=concept,
        unit="USD",
        period_start=start,
        period_end=end,
        value=value,
        source="company_facts",
        content_hash=hashlib.sha256(f"{accession}|{concept}|{start}|{end}|{value}".encode()).hexdigest(),
        fetched_at=datetime(2026, 2, 12, tzinfo=timezone.utc),
    )


async def _file_later_10k(db_session, cik: str, *, edgar_fy: int, facts: list[RawFact]) -> None:
    """A FY2025 10-K (statements end 2025-12-31) carrying whatever `facts` say."""
    db_session.add(
        Filing(
            accession_number=LATER_10K,
            issuer_cik=cik,
            form_type="10-K",
            filing_date=date(2026, 2, 11),
            fiscal_year=edgar_fy,
            fiscal_year_end=date(2025, 12, 31),
        )
    )
    await db_session.flush()  # raw_facts FK to filings
    db_session.add_all(facts)
    await db_session.flush()


async def _current(db_session, concept: str, year: int) -> CanonicalFact | None:
    return (
        await db_session.execute(
            select(CanonicalFact).where(
                CanonicalFact.canonical_concept == concept,
                CanonicalFact.fiscal_year == year,
                CanonicalFact.superseded.is_(False),
            )
        )
    ).scalars().first()


@requires_db
async def test_original_filing_mislabelled_one_year_early_is_still_the_original(db_session) -> None:
    """NVDA shape: EDGAR labels the FY2024 original as fy 2023. A later 10-K restates
    FY2024 as a comparative. The original still wins, with no ambiguity flag."""
    cik = await _ingest(db_session)
    original = await db_session.get(Filing, FY2024_10K)
    original.fiscal_year = 2023
    # A forward-dated duration fact (guidance for the coming year) ends AFTER the filing
    # date. It is not a statement period and must not move the filing to 2025.
    db_session.add(
        _fact(FY2024_10K, "ForwardLookingGuidanceUnmapped", 1, date(2025, 12, 31), date(2025, 1, 1))
    )
    await _file_later_10k(
        db_session,
        cik,
        edgar_fy=2025,
        facts=[
            _fact(LATER_10K, "Revenues", 9000000000, date(2025, 12, 31), date(2025, 1, 1)),
            _fact(LATER_10K, "Assets", 13000000000, date(2024, 12, 31)),  # restated comparative
        ],
    )

    counts = await canonicalize_issuer(db_session, cik)

    assert counts["ambiguities_flagged"] == 0
    fact = await _current(db_session, "total_assets", 2024)
    assert fact is not None
    assert fact.value == Decimal("13100000000")
    assert fact.accession_number == FY2024_10K


@requires_db
async def test_a_subsequent_event_after_year_end_does_not_move_the_filing_to_next_year(
    db_session,
) -> None:
    """QSR shape: each 10-K tags the dividend declared in February as a one-day
    duration after the year end but before the filing date (KO: an acquisition closed
    2020-01-02). Only a full-year statement period sets the filing's year."""
    cik = await _ingest(db_session)
    db_session.add(
        _fact(FY2024_10K, "CommonStockDividendsPerShareDeclared", 1, date(2025, 2, 5), date(2025, 2, 5))
    )
    await _file_later_10k(
        db_session,
        cik,
        edgar_fy=2025,
        facts=[
            _fact(LATER_10K, "Revenues", 9000000000, date(2025, 12, 31), date(2025, 1, 1)),
            _fact(LATER_10K, "Assets", 13000000000, date(2024, 12, 31)),  # restated comparative
        ],
    )

    counts = await canonicalize_issuer(db_session, cik)

    assert counts["ambiguities_flagged"] == 0
    fact = await _current(db_session, "total_assets", 2024)
    assert fact is not None
    assert fact.value == Decimal("13100000000")
    assert fact.accession_number == FY2024_10K


@requires_db
async def test_later_filing_mislabelled_as_this_year_does_not_tie_with_the_original(db_session) -> None:
    """SHOP shape: EDGAR labels a FY2025 10-K as fy 2024, and it carries a restated
    FY2024 comparative. It is a comparative, not a second FY2024 original."""
    cik = await _ingest(db_session)
    await _file_later_10k(
        db_session,
        cik,
        edgar_fy=2024,
        facts=[
            _fact(LATER_10K, "Revenues", 9000000000, date(2025, 12, 31), date(2025, 1, 1)),
            _fact(LATER_10K, "Assets", 14000000000, date(2025, 12, 31)),
            _fact(LATER_10K, "Assets", 13000000000, date(2024, 12, 31)),  # restated comparative
        ],
    )

    counts = await canonicalize_issuer(db_session, cik)

    assert counts["ambiguities_flagged"] == 0
    fy2024 = await _current(db_session, "total_assets", 2024)
    assert fy2024 is not None
    assert fy2024.value == Decimal("13100000000")
    assert fy2024.accession_number == FY2024_10K
    fy2025 = await _current(db_session, "total_assets", 2025)
    assert fy2025 is not None
    assert fy2025.value == Decimal("14000000000")
    assert fy2025.accession_number == LATER_10K
