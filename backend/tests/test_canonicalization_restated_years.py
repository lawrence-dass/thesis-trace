"""Ops 33 — years reported only as comparatives follow a published rule (AD-3).

D-33-1: an amendment replaces the filing it amends, for every year that filing carries.
D-33-2: with no original, the earliest annual report showing the figure wins.

Every filer here is synthetic, shaped on a real case from the dev store (the story's
evidence table). Values are literals taken from those filings, never rebuilt with the
code under test.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.models import CanonicalFact, DataQualityIssue, Filing, IssueStatus, Issuer, RawFact
from canonicalization.canonicalize import canonicalize_issuer
from canonicalization.mappings import seed_concept_mappings
from ingestion.company_facts import parse_company_facts
from raw_store.repository import persist_company_facts
from tests.conftest import requires_db

FIXTURES = Path(__file__).parent / "fixtures"
CIK = "0000000333"
M = 1_000_000


async def _filer(db_session) -> None:
    db_session.add(Issuer(cik=CIK, ticker="RST", name="Restated Years Filer"))
    await seed_concept_mappings(db_session)
    await db_session.flush()


async def _filing(
    db_session,
    accession: str,
    *,
    form: str,
    filed: date,
    year_end: date,
    revenue: dict[date, int] | None = None,
) -> None:
    """One annual filing; `revenue` maps a fiscal year's END to its figure in millions.

    The filing's own year is carried too, so Ops 32's derived period puts it where its
    statements say. A filing with no revenue (a Part III amendment) carries no facts.
    """
    db_session.add(
        Filing(
            accession_number=accession,
            issuer_cik=CIK,
            form_type=form,
            filing_date=filed,
            fiscal_year=year_end.year,
            fiscal_year_end=year_end,
        )
    )
    await db_session.flush()
    for end, millions in (revenue or {}).items():
        db_session.add(
            RawFact(
                accession_number=accession,
                taxonomy="us-gaap",
                concept="Revenues",
                unit="USD",
                period_start=end - timedelta(days=364),
                period_end=end,
                value=millions * M,
                source="company_facts",
                content_hash=f"{accession}-{end}",
                fetched_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            )
        )
    await db_session.flush()


async def _revenue(db_session, year: int) -> list[CanonicalFact]:
    return list(
        (
            await db_session.execute(
                select(CanonicalFact).where(
                    CanonicalFact.issuer_cik == CIK,
                    CanonicalFact.canonical_concept == "revenue",
                    CanonicalFact.fiscal_year == year,
                    CanonicalFact.superseded.is_(False),
                )
            )
        ).scalars()
    )


async def _open_warnings(db_session) -> list[DataQualityIssue]:
    return [
        i
        for i in (await db_session.execute(select(DataQualityIssue))).scalars()
        if i.issue_type == "ambiguous_selection" and i.status == IssueStatus.needs_review
    ]


# AAPL's shape. FY2008 predates its XBRL, so no original exists. The FY2009 10-K
# carries FY2008 as 32,479M; its 10-K/A of 2010-01-25 restates it to 37,491M.
FY08, FY09, FY10 = date(2008, 9, 27), date(2009, 9, 26), date(2010, 9, 25)
AAPL_10K = "0001193125-09-214859"
AAPL_10KA = "0001193125-10-012091"


@requires_db
async def test_an_amendment_replaces_the_comparatives_of_the_filing_it_amends(db_session) -> None:
    """D-33-1. Only the 10-K and its 10-K/A show FY2008, so the earliest-report rule
    alone would pick the 10-K's 32,479M. The amendment replaces that filing."""
    await _filer(db_session)
    await _filing(db_session, AAPL_10K, form="10-K", filed=date(2009, 10, 27), year_end=FY09,
                  revenue={FY08: 32_479, FY09: 36_537})
    await _filing(db_session, AAPL_10KA, form="10-K/A", filed=date(2010, 1, 25), year_end=FY09,
                  revenue={FY08: 37_491, FY09: 42_905})

    counts = await canonicalize_issuer(db_session, CIK)

    (fy08,) = await _revenue(db_session, 2008)
    assert fy08.value == Decimal("37491000000")
    assert fy08.accession_number == AAPL_10KA
    assert counts["ambiguities_flagged"] == 0
    assert await _open_warnings(db_session) == []


@requires_db
async def test_a_part_iii_amendment_displaces_nothing(db_session) -> None:
    """A 10-K/A carrying no financial facts (CP's April amendments) amends the 10-K,
    but has no figure to put in its place: the 10-K's comparative stays the earliest
    report, and the later report's restatement does not win by default."""
    await _filer(db_session)
    await _filing(db_session, AAPL_10K, form="10-K", filed=date(2009, 10, 27), year_end=FY09,
                  revenue={FY08: 32_479, FY09: 36_537})
    await _filing(db_session, AAPL_10KA, form="10-K/A", filed=date(2010, 1, 25), year_end=FY09)
    await _filing(db_session, "0001193125-10-238044", form="10-K", filed=date(2010, 10, 27),
                  year_end=FY10, revenue={FY08: 37_491, FY09: 42_905, FY10: 65_225})

    await canonicalize_issuer(db_session, CIK)

    (fy08,) = await _revenue(db_session, 2008)
    assert fy08.value == Decimal("32479000000")
    assert fy08.accession_number == AAPL_10K


@requires_db
async def test_an_amendments_fallback_does_not_displace_a_different_measurement(db_session) -> None:
    """Weighted-average shares in an amendment do not restate closing shares."""
    await _filer(db_session)
    await _filing(db_session, AAPL_10K, form="10-K", filed=date(2009, 10, 27),
                  year_end=FY09, revenue={FY08: 32_479, FY09: 36_537})
    await _filing(db_session, AAPL_10KA, form="10-K/A", filed=date(2010, 1, 25),
                  year_end=FY09, revenue={FY09: 42_905})
    for accession, concept, start, value in [
        (AAPL_10K, "CommonStockSharesOutstanding", None, 100_000_000),
        (AAPL_10KA, "WeightedAverageNumberOfSharesOutstandingBasic", FY08 - timedelta(days=364),
         90_000_000),
    ]:
        db_session.add(RawFact(
            accession_number=accession, taxonomy="us-gaap", concept=concept, unit="shares",
            period_start=start, period_end=FY08, value=value, source="company_facts",
            content_hash=f"shares-{accession}",
            fetched_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        ))
    await db_session.flush()

    await canonicalize_issuer(db_session, CIK)

    (shares,) = (
        await db_session.execute(select(CanonicalFact).where(
            CanonicalFact.issuer_cik == CIK,
            CanonicalFact.canonical_concept == "shares_outstanding",
            CanonicalFact.fiscal_year == 2008,
            CanonicalFact.superseded.is_(False),
        ))
    ).scalars()
    assert shares.value == Decimal("100000000")
    assert shares.accession_number == AAPL_10K


@requires_db
async def test_two_different_amendments_of_one_filing_stay_flagged(db_session) -> None:
    """Both amendments replace the same 10-K and neither replaces the other: the
    rules cannot choose, so the year stays blank with a warning."""
    await _filer(db_session)
    await _filing(db_session, AAPL_10K, form="10-K", filed=date(2009, 10, 27), year_end=FY09,
                  revenue={FY08: 32_479, FY09: 36_537})
    await _filing(db_session, AAPL_10KA, form="10-K/A", filed=date(2010, 1, 25), year_end=FY09,
                  revenue={FY08: 37_491, FY09: 42_905})
    await _filing(db_session, "0001193125-10-099999", form="10-K/A", filed=date(2010, 3, 1),
                  year_end=FY09, revenue={FY08: 37_500, FY09: 42_905})

    counts = await canonicalize_issuer(db_session, CIK)

    assert await _revenue(db_session, 2008) == []
    assert counts["ambiguities_flagged"] == 1
    (warning,) = await _open_warnings(db_session)
    assert warning.detail["values"] == ["37491000000.000000", "37500000000.000000"]


@requires_db
async def test_an_amendment_matching_two_originals_replaces_neither(db_session) -> None:
    """"The filing it amends" must be exactly one filing. With two 10-Ks for the same
    period the amendment is not matched, so it replaces nothing and keeps its own
    date: the earliest report, the first 10-K, wins."""
    await _filer(db_session)
    await _filing(db_session, AAPL_10K, form="10-K", filed=date(2009, 10, 27), year_end=FY09,
                  revenue={FY08: 32_479, FY09: 36_537})
    await _filing(db_session, "0001193125-09-230000", form="10-K", filed=date(2009, 11, 16),
                  year_end=FY09, revenue={FY08: 32_479, FY09: 36_537})
    await _filing(db_session, AAPL_10KA, form="10-K/A", filed=date(2010, 1, 25), year_end=FY09,
                  revenue={FY08: 37_491, FY09: 42_905})

    await canonicalize_issuer(db_session, CIK)

    (fy08,) = await _revenue(db_session, 2008)
    assert fy08.value == Decimal("32479000000")
    assert fy08.accession_number == AAPL_10K


# KO's shape. The FY2017 10-K tagged revenue under a concept the mapping does not
# read, so no original exists. The FY2018 10-K shows 35,410M; the FY2019 10-K
# restates it to 36,212M.
FY17, FY18, FY19 = date(2017, 12, 31), date(2018, 12, 31), date(2019, 12, 31)
KO_FY2018 = "0000021344-19-000014"
KO_FY2019 = "0000021344-20-000006"


@requires_db
async def test_with_no_original_the_earliest_report_wins(db_session) -> None:
    """D-33-2, and the warning it decides closes itself."""
    await _filer(db_session)
    await _filing(db_session, KO_FY2018, form="10-K", filed=date(2019, 2, 21), year_end=FY18,
                  revenue={FY17: 35_410, FY18: 34_300})
    await _filing(db_session, KO_FY2019, form="10-K", filed=date(2020, 2, 24), year_end=FY19,
                  revenue={FY17: 36_212, FY18: 34_300, FY19: 37_266})
    warning = DataQualityIssue(
        accession_number=KO_FY2018,
        issue_type="ambiguous_selection",
        detail={"canonical_concept": "revenue", "fiscal_year": 2017,
                "values": ["35410000000.000000", "36212000000.000000"]},
        status=IssueStatus.needs_review,
        raised_by="canonicalization",
    )
    db_session.add(warning)
    await db_session.flush()

    counts = await canonicalize_issuer(db_session, CIK)

    (fy17,) = await _revenue(db_session, 2017)
    assert fy17.value == Decimal("35410000000")
    assert fy17.accession_number == KO_FY2018
    assert counts["ambiguities_flagged"] == 0
    assert counts["ambiguities_resolved"] == 1
    assert warning.status == IssueStatus.resolved


@requires_db
async def test_the_earliest_report_never_outranks_an_original(db_session) -> None:
    """An original filed LATE, after a report carrying the same year as a comparative,
    still wins: D-33-2 applies only where no original exists."""
    await _filer(db_session)
    await _filing(db_session, KO_FY2018, form="10-K", filed=date(2019, 2, 21), year_end=FY18,
                  revenue={FY17: 35_410, FY18: 34_300})
    await _filing(db_session, "0000021344-19-000099", form="10-K", filed=date(2019, 6, 3),
                  year_end=FY17, revenue={FY17: 35_400})

    await canonicalize_issuer(db_session, CIK)

    (fy17,) = await _revenue(db_session, 2017)
    assert fy17.value == Decimal("35400000000")
    assert fy17.accession_number == "0000021344-19-000099"


@requires_db
async def test_real_bce_fy2016_takes_the_fy2017_40f(db_session) -> None:
    """Real EDGAR data, not a synthetic filer. BCE's trimmed fixture carries both 40-Fs
    that disagree about FY2016 (its first XBRL comparative year, so no original):
    the FY2017 40-F of 2018-03-14 and the FY2018 40-F of 2019-03-13. The earlier wins.
    Equity's 18,916M also appears in a 6-K, which is not an annual report and never
    competes."""
    parsed = parse_company_facts(json.loads((FIXTURES / "bce_company_facts.json").read_text()))
    await persist_company_facts(db_session, parsed, ticker="BCE")
    await seed_concept_mappings(db_session)

    await canonicalize_issuer(db_session, parsed.cik)

    facts = {
        f.canonical_concept: f
        for f in (
            await db_session.execute(
                select(CanonicalFact).where(
                    CanonicalFact.issuer_cik == parsed.cik,
                    CanonicalFact.fiscal_year == 2016,
                    CanonicalFact.superseded.is_(False),
                )
            )
        ).scalars()
    }
    assert facts["ppe_net"].value == Decimal("22346000000")
    assert facts["ppe_net"].accession_number == "0000718940-18-000012"
    assert facts["stockholders_equity"].value == Decimal("17854000000")
    assert facts["stockholders_equity"].accession_number == "0000718940-18-000012"
    warnings = {
        (i.detail["canonical_concept"], i.detail["fiscal_year"]) for i in await _open_warnings(db_session)
    }
    assert ("ppe_net", 2016) not in warnings
    assert ("stockholders_equity", 2016) not in warnings


@requires_db
async def test_two_reports_filed_the_same_day_stay_flagged(db_session) -> None:
    """A late filer catching up files two annual reports on one day. Neither is
    earlier, so a disagreement between them stays a warning."""
    await _filer(db_session)
    await _filing(db_session, KO_FY2018, form="10-K", filed=date(2020, 2, 24), year_end=FY18,
                  revenue={FY17: 35_410, FY18: 34_300})
    await _filing(db_session, KO_FY2019, form="10-K", filed=date(2020, 2, 24), year_end=FY19,
                  revenue={FY17: 36_212, FY18: 34_300, FY19: 37_266})

    counts = await canonicalize_issuer(db_session, CIK)

    assert await _revenue(db_session, 2017) == []
    assert counts["ambiguities_flagged"] == 1
    (warning,) = await _open_warnings(db_session)
    assert warning.detail["values"] == ["35410000000.000000", "36212000000.000000"]


@requires_db
async def test_an_amendment_does_not_replace_a_different_period_in_the_same_year(db_session) -> None:
    """An absent December original does not make a June report its amendment's target."""
    await _filer(db_session)
    comparative = date(2008, 6, 30)
    await _filing(db_session, AAPL_10K, form="10-K", filed=date(2009, 8, 20),
                  year_end=date(2009, 6, 30), revenue={comparative: 32_479})
    await _filing(db_session, AAPL_10KA, form="10-K/A", filed=date(2010, 3, 1),
                  year_end=date(2009, 12, 31), revenue={comparative: 37_491})

    await canonicalize_issuer(db_session, CIK)

    (fy08,) = await _revenue(db_session, 2008)
    assert fy08.value == Decimal("32479000000")
    assert fy08.accession_number == AAPL_10K
