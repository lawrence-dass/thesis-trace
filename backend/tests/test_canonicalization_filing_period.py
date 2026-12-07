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

import pytest
from sqlalchemy import select

from app.models import CanonicalFact, DataQualityIssue, Filing, Issuer, IssueStatus, RawFact
from canonicalization.canonicalize import _filing_period_years, canonicalize_issuer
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
    # Independently pin the stored-end upper bound: this period is before filing,
    # but after the stored year end, so the filing-date guard alone cannot reject it.
    db_session.add(
        _fact(FY2024_10K, "SubsequentAnnualPeriodUnmapped", 1, date(2025, 1, 1), date(2024, 1, 2))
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
@pytest.mark.parametrize("candidate_kind", ["nonfinancial", "future"])
async def test_only_filed_financial_periods_can_correct_a_stored_year_end(
    db_session, candidate_kind,
) -> None:
    cik = await _ingest(db_session)
    original = await db_session.get(Filing, FY2024_10K)
    assert original is not None
    original.fiscal_year_end = date(2025, 1, 31)
    candidate = _fact(
        FY2024_10K, "UnmappedPeriodDisclosure", 1,
        date(2025, 1, 31), date(2024, 2, 1),
    )
    if candidate_kind == "nonfinancial":
        candidate.taxonomy = "dei"
        candidate.unit = "pure"
    else:
        original.filing_date = date(2025, 1, 15)  # guidance ends after this filing
    db_session.add(candidate)
    await _file_later_10k(
        db_session, cik, edgar_fy=2025,
        facts=[
            _fact(LATER_10K, "Revenues", 9000000000, date(2025, 12, 31), date(2025, 1, 1)),
            _fact(LATER_10K, "Assets", 13000000000, date(2024, 12, 31)),
        ],
    )
    counts = await canonicalize_issuer(db_session, cik)
    assert counts["ambiguities_flagged"] == 0
    fact = await _current(db_session, "total_assets", 2024)
    assert fact is not None
    assert fact.value == Decimal("13100000000")
    assert fact.accession_number == FY2024_10K


@requires_db
async def test_an_ifrs_statement_period_corrects_a_late_stored_year_end(db_session) -> None:
    """BCE-shaped 40-F evidence must remain usable alongside us-gaap evidence."""
    cik = "0000000032"
    prior = "0000000032-19-000001"
    original = "0000000032-20-000001"
    later = "0000000032-21-000001"
    db_session.add(Issuer(cik=cik, ticker="IFRS", name="Synthetic IFRS filer"))
    await db_session.flush()
    db_session.add_all([
        # The issuer's other annual reports establish its normal December close;
        # the late stored 2019 end is the anomalous one (as in the BCE inventory).
        Filing(
            accession_number=prior, issuer_cik=cik, form_type="40-F",
            filing_date=date(2019, 3, 13), fiscal_year=2018,
            fiscal_year_end=date(2018, 12, 31),
        ),
        Filing(
            accession_number=original, issuer_cik=cik, form_type="40-F",
            filing_date=date(2020, 3, 11), fiscal_year=2019,
            fiscal_year_end=date(2020, 2, 5),
        ),
        Filing(
            accession_number=later, issuer_cik=cik, form_type="40-F",
            filing_date=date(2021, 3, 11), fiscal_year=2020,
            fiscal_year_end=date(2020, 12, 31),
        ),
    ])
    await db_session.flush()
    facts = [
        _fact(prior, "Revenue", 900000000, date(2018, 12, 31), date(2018, 1, 1)),
        _fact(original, "Revenue", 1000000000, date(2019, 12, 31), date(2019, 1, 1)),
        _fact(original, "Assets", 13100000000, date(2019, 12, 31)),
        _fact(later, "Revenue", 2000000000, date(2020, 12, 31), date(2020, 1, 1)),
        _fact(later, "Assets", 13000000000, date(2019, 12, 31)),
    ]
    for fact in facts:
        fact.taxonomy = "ifrs-full"
        fact.unit = "CAD"
    db_session.add_all(facts)
    await seed_concept_mappings(db_session)

    counts = await canonicalize_issuer(db_session, cik)

    assert counts["ambiguities_flagged"] == 0
    rows = list((await db_session.execute(
        select(CanonicalFact).where(
            CanonicalFact.issuer_cik == cik,
            CanonicalFact.canonical_concept == "total_assets",
            CanonicalFact.fiscal_year == 2019,
            CanonicalFact.superseded.is_(False),
        )
    )).scalars())
    assert len(rows) == 1
    assert rows[0].value == Decimal("13100000000")
    assert rows[0].accession_number == original


def test_a_statement_period_ending_on_filing_day_is_not_rejected() -> None:
    """The filing-date guard is inclusive, matching ingestion's annual-period rule."""
    accession = "0000000032-25-000001"
    filing = Filing(
        accession_number=accession, issuer_cik="0000000032", form_type="10-K",
        filing_date=date(2025, 1, 1), fiscal_year=2025,
        fiscal_year_end=date(2025, 1, 1),
    )
    periods = [
        _fact(accession, "AnnualPeriod", 1, date(2024, 12, 31), date(2024, 1, 1)),
        _fact(accession, "AnnualPeriod", 1, date(2025, 1, 1), date(2024, 1, 2)),
    ]
    assert _filing_period_years({accession: filing}, periods) == {accession: 2025}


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


@requires_db
async def test_a_new_conflict_after_automatic_resolution_gets_a_visible_warning(db_session) -> None:
    cik = await _ingest(db_session)
    await canonicalize_issuer(db_session, cik)
    old_issue = DataQualityIssue(
        accession_number=FY2024_10K,
        issue_type="ambiguous_selection",
        detail={"canonical_concept": "total_assets", "fiscal_year": 2024,
                "values": ["13000000000", "13100000000"]},
        status=IssueStatus.needs_review,
        raised_by="canonicalization",
    )
    db_session.add(old_issue)
    await db_session.flush()
    closed = await canonicalize_issuer(db_session, cik)
    assert closed["ambiguities_resolved"] == 1
    assert old_issue.status == IssueStatus.resolved
    historical_detail = dict(old_issue.detail)

    db_session.add(_fact(FY2024_10K, "Assets", 13200000000, date(2024, 12, 31)))
    await db_session.flush()
    recurrent = await canonicalize_issuer(db_session, cik)
    assert recurrent["ambiguities_flagged"] == 1
    issues = list((await db_session.execute(
        select(DataQualityIssue).where(DataQualityIssue.issue_type == "ambiguous_selection")
    )).scalars())
    assert len(issues) == 2  # historical resolution stays; one new conflict is visible
    open_rows = [issue for issue in issues if issue.status == IssueStatus.needs_review]
    assert len(open_rows) == 1
    assert open_rows[0].detail["values"] == ["13100000000.000000", "13200000000.000000"]
    assert old_issue.status == IssueStatus.resolved
    assert old_issue.detail == historical_detail
    again = await canonicalize_issuer(db_session, cik)
    assert again["ambiguities_flagged"] == 0
    assert len(list((await db_session.execute(
        select(DataQualityIssue).where(DataQualityIssue.issue_type == "ambiguous_selection")
    )).scalars())) == 2


@requires_db
@pytest.mark.parametrize("status", [IssueStatus.dismissed, IssueStatus.resolved])
async def test_a_manual_ambiguity_decision_is_not_reopened(db_session, status) -> None:
    cik = await _ingest(db_session)
    await canonicalize_issuer(db_session, cik)
    issue = DataQualityIssue(
        accession_number=FY2024_10K,
        issue_type="ambiguous_selection",
        detail={
            "canonical_concept": "total_assets", "fiscal_year": 2024,
            "values": ["13100000000", "13200000000"],
            "disposition": {"verdict": "accepted", "by": "dispositions_v1"},
        },
        status=status,
        raised_by="canonicalization",
    )
    db_session.add(issue)
    db_session.add(_fact(FY2024_10K, "Assets", 13200000000, date(2024, 12, 31)))
    await db_session.flush()
    counts = await canonicalize_issuer(db_session, cik)
    assert counts["ambiguities_flagged"] == 0
    rows = list((await db_session.execute(
        select(DataQualityIssue).where(DataQualityIssue.issue_type == "ambiguous_selection")
    )).scalars())
    assert len(rows) == 1
    assert rows[0].id == issue.id and rows[0].status == status


@requires_db
async def test_resolution_cites_the_filing_the_equal_value_policy_actually_retains(db_session) -> None:
    cik = await _ingest(db_session)
    await canonicalize_issuer(db_session, cik)
    original = await _current(db_session, "total_assets", 2024)
    assert original is not None
    amendment = "0001594805-25-000099"
    db_session.add(Filing(
        accession_number=amendment, issuer_cik=cik, form_type="10-K/A",
        filing_date=date(2025, 6, 30), fiscal_year=2024,
        fiscal_year_end=date(2024, 12, 31),
    ))
    await db_session.flush()
    db_session.add(_fact(amendment, "Assets", 13100000000, date(2024, 12, 31)))
    issue = DataQualityIssue(
        accession_number=FY2024_10K, issue_type="ambiguous_selection",
        detail={"canonical_concept": "total_assets", "fiscal_year": 2024,
                "values": ["13000000000", "13100000000"]},
        status=IssueStatus.needs_review, raised_by="canonicalization",
    )
    db_session.add(issue)
    await db_session.flush()
    counts = await canonicalize_issuer(db_session, cik)
    assert counts["ambiguities_resolved"] == 1
    assert counts["canonical_facts_superseded"] == 0
    retained = await _current(db_session, "total_assets", 2024)
    assert retained is not None and retained.id == original.id
    assert retained.accession_number == FY2024_10K
    assert issue.detail["disposition"]["accession_number"] == FY2024_10K
    assert issue.detail["resolution"] == (
        "Resolved: ThesisTrace's source-selection rules now choose 13,100,000,000 "
        "from the 10-K filed 2025-02-11."
    )


@requires_db
async def test_resolution_cites_the_replacement_filing_and_its_changed_value(db_session) -> None:
    cik = await _ingest(db_session)
    await canonicalize_issuer(db_session, cik)
    original = await _current(db_session, "total_assets", 2024)
    assert original is not None
    amendment = "0001594805-25-000099"
    db_session.add(Filing(
        accession_number=amendment, issuer_cik=cik, form_type="10-K/A",
        filing_date=date(2025, 6, 30), fiscal_year=2024,
        fiscal_year_end=date(2024, 12, 31),
    ))
    await db_session.flush()
    db_session.add(_fact(amendment, "Assets", 13200000000, date(2024, 12, 31)))
    issue = DataQualityIssue(
        accession_number=FY2024_10K, issue_type="ambiguous_selection",
        detail={"canonical_concept": "total_assets", "fiscal_year": 2024,
                "values": ["13000000000", "13100000000"]},
        status=IssueStatus.needs_review, raised_by="canonicalization",
    )
    db_session.add(issue)
    await db_session.flush()

    counts = await canonicalize_issuer(db_session, cik)

    assert counts["ambiguities_resolved"] == 1
    assert counts["canonical_facts_superseded"] == 1
    replacement = await _current(db_session, "total_assets", 2024)
    assert replacement is not None and replacement.id != original.id
    assert original.superseded is True
    assert replacement.value == Decimal("13200000000")
    assert replacement.accession_number == amendment
    assert issue.status == IssueStatus.resolved
    assert issue.detail["disposition"]["accession_number"] == amendment
    assert issue.detail["resolution"] == (
        "Resolved: ThesisTrace's source-selection rules now choose 13,200,000,000 "
        "from the 10-K/A filed 2025-06-30."
    )
