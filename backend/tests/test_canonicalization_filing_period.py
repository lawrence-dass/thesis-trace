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

from app.models import CanonicalFact, DataQualityIssue, Filing, IssueStatus, RawFact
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
async def test_a_late_stored_year_end_is_corrected_to_the_statement_period(db_session) -> None:
    """BCE shape: the FY2019 40-F's stored year end is 2020-02-05, five weeks after its
    statements end (SU and OTEX likewise). It is corrected to the full-year statement
    period, and a one-day subsequent event inside that gap (QSR tags February
    dividends this way; KO an acquisition closed 2020-01-02) is not a statement
    period, so it cannot pull the filing into the next year."""
    cik = await _ingest(db_session)
    original = await db_session.get(Filing, FY2024_10K)
    original.fiscal_year_end = date(2025, 2, 5)  # late, as stored for BCE FY2019
    db_session.add(
        _fact(FY2024_10K, "CommonStockDividendsPerShareDeclared", 1, date(2025, 1, 20), date(2025, 1, 20))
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
async def test_an_open_warning_the_rules_now_decide_closes_itself(db_session) -> None:
    """A warning raised before the rules could decide its year closes on the next pass,
    even when that pass finds the same winner as the last one. The record stays, with
    a plain-language resolution, and a hand-written disposition is kept, not lost."""
    cik = await _ingest(db_session)
    await canonicalize_issuer(db_session, cik)  # total_assets FY2024 already selected
    db_session.add(
        DataQualityIssue(
            accession_number=FY2024_10K,
            issue_type="ambiguous_selection",
            detail={
                "canonical_concept": "total_assets",
                "fiscal_year": 2024,
                "values": ["13000000000", "13100000000"],
                "resolution": "The same figure was filed at two precisions.",
                "disposition": {"verdict": "accepted", "by": "dispositions_v1"},
            },
            status=IssueStatus.needs_review,
            raised_by="canonicalization",
        )
    )
    await db_session.flush()

    counts = await canonicalize_issuer(db_session, cik)

    assert counts["ambiguities_resolved"] == 1
    issue = (
        await db_session.execute(
            select(DataQualityIssue).where(DataQualityIssue.issue_type == "ambiguous_selection")
        )
    ).scalars().one()
    assert issue.status == IssueStatus.resolved
    assert issue.detail["resolution"] == (
        "Resolved: ThesisTrace's source-selection rules now choose 13,100,000,000 "
        "from the 10-K filed 2025-02-11."
    )
    assert issue.detail["disposition"]["by"] == "canonicalization"
    assert issue.detail["disposition"]["accession_number"] == FY2024_10K
    assert issue.detail["previous_disposition"] == {
        "disposition": {"verdict": "accepted", "by": "dispositions_v1"},
        "resolution": "The same figure was filed at two precisions.",
    }
    assert issue.detail["values"] == ["13000000000", "13100000000"]  # history kept

    again = await canonicalize_issuer(db_session, cik)
    assert again["ambiguities_resolved"] == 0  # idempotent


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
