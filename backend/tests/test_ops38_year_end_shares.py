"""Ops 38 (#242): shares_outstanding is the count AT the fiscal year end, or none.

Covers the AD-3 rule-0 exception's boundary (AC 5), the literal figures from the
filings (AC 3), and the absence of a weighted-average fallback (AC 1, AC 4).

Literals are the filers' own figures, never rebuilt with the code under test:
SHOP FY2025 1,303,904,301 (statement of equity, CommonStockMember); KO FY2025
4,302,000,000 and FY2010 3,520,000,000 - 1,228,000,000 = 2,292,000,000; CPB FY2025
323,000,000 - 25,000,000 = 298,000,000 (treasury tagged negative); BCE FY2023
912,274,545 (40-F cover count, December 31).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
import yaml
from sqlalchemy import select

from app.models import CanonicalFact, ConceptMapping, Filing, Issuer, RawFact
from canonicalization.canonicalize import canonicalize_issuer
from canonicalization.mappings import EQUITY_COMPONENTS_AXIS, seed_concept_mappings
from canonicalization.mappings.engine import _load_taxonomy_rules
from tests.conftest import requires_db

EQUITY = EQUITY_COMPONENTS_AXIS
CLASS = "us-gaap:StatementClassOfStockAxis"
COMMON = "us-gaap:CommonStockMember"
OUTSTANDING = "CommonStockSharesOutstanding"

SHOP, KO, CPB, BCE = "0001594805", "0000021344", "0000016732", "0000718940"


async def _issuer(db_session, cik: str, ticker: str) -> None:
    db_session.add(Issuer(cik=cik, ticker=ticker, name=f"{ticker} Inc", sector="Test"))
    await db_session.flush()


async def _filing(db_session, cik: str, accn: str, fye: date, form_type: str = "10-K") -> None:
    db_session.add(
        Filing(
            accession_number=accn,
            issuer_cik=cik,
            form_type=form_type,
            filing_date=date(fye.year + 1, 2, 15) if fye.month == 12 else date(fye.year, fye.month + 1, 20),
            fiscal_year=fye.year,
            fiscal_year_end=fye,
        )
    )
    await db_session.flush()


def _fact(
    accn: str,
    concept: str,
    period_end: date,
    value: int,
    tag: str,
    *,
    dimensions: dict[str, str] | None = None,
    taxonomy: str = "us-gaap",
) -> RawFact:
    return RawFact(
        accession_number=accn,
        taxonomy=taxonomy,
        concept=concept,
        unit="shares",
        period_start=None,
        period_end=period_end,
        value=value,
        dimensions=dimensions,
        source="inline_xbrl" if dimensions else "company_facts",
        content_hash=tag,
        fetched_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


async def _canonical(db_session, cik: str, concept: str = "shares_outstanding") -> dict[int, CanonicalFact]:
    await db_session.flush()
    await seed_concept_mappings(db_session)
    await canonicalize_issuer(db_session, cik)
    rows = (
        await db_session.execute(
            select(CanonicalFact).where(
                CanonicalFact.issuer_cik == cik,
                CanonicalFact.canonical_concept == concept,
                CanonicalFact.superseded.is_(False),
            )
        )
    ).scalars().all()
    return {r.fiscal_year: r for r in rows}


# --- AC 3: literal figures ---------------------------------------------------


@requires_db
async def test_shop_fy2025_reads_the_statement_of_equity_count(db_session) -> None:
    """SHOP tags no plain count; its only year-end count is the equity-component one."""
    await _issuer(db_session, SHOP, "SHOP")
    accn, fye = "0001594805-26-000010", date(2025, 12, 31)
    await _filing(db_session, SHOP, accn, fye)
    db_session.add_all(
        [
            _fact(accn, OUTSTANDING, fye, 1_303_904_301, "shop-equity", dimensions={EQUITY: COMMON}),
            # The per-class counts it is the sum of: never candidates themselves.
            _fact(accn, OUTSTANDING, fye, 1_225_830_706, "shop-a", dimensions={CLASS: "us-gaap:CommonClassAMember"}),
            _fact(accn, OUTSTANDING, fye, 78_073_594, "shop-b", dimensions={CLASS: "us-gaap:CommonClassBMember"}),
            # The weighted average it used to read: never a source again (AC 1).
            _fact(accn, "WeightedAverageNumberOfSharesOutstandingBasic", fye, 1_298_955_860, "shop-wavg"),
        ]
    )

    rows = await _canonical(db_session, SHOP)

    assert len(rows) == 1
    assert Decimal(str(rows[2025].value)) == Decimal("1303904301")
    assert rows[2025].derivation is None


@requires_db
async def test_ko_counts_from_the_equity_member_and_from_issued_minus_treasury(db_session) -> None:
    await _issuer(db_session, KO, "KO")
    fy2010, fy2025 = date(2010, 12, 31), date(2025, 12, 31)
    a2010, a2025 = "0000021344-11-000008", "0000021344-26-000012"
    await _filing(db_session, KO, a2010, fy2010)
    await _filing(db_session, KO, a2025, fy2025)
    db_session.add_all(
        [
            # FY2010: no outstanding count in any form, issued and treasury undimensioned.
            _fact(a2010, "CommonStockSharesIssued", fy2010, 3_520_000_000, "ko10-issued"),
            _fact(a2010, "TreasuryStockShares", fy2010, 1_228_000_000, "ko10-treasury"),
            # FY2025: all three. The filed count wins; the identity reproduces it.
            _fact(a2025, OUTSTANDING, fy2025, 4_302_000_000, "ko25-equity", dimensions={EQUITY: COMMON}),
            _fact(a2025, "CommonStockSharesIssued", fy2025, 7_040_000_000, "ko25-issued"),
            _fact(a2025, "TreasuryStockShares", fy2025, 2_738_000_000, "ko25-treasury"),
        ]
    )

    rows = await _canonical(db_session, KO)

    assert len(rows) == 2
    assert Decimal(str(rows[2010].value)) == Decimal("2292000000")
    assert rows[2010].derivation == "shares_issued_minus_treasury"
    assert Decimal(str(rows[2025].value)) == Decimal("4302000000")
    assert rows[2025].derivation is None


@requires_db
async def test_cpb_negative_equity_treasury_is_subtracted_as_a_count(db_session) -> None:
    await _issuer(db_session, CPB, "CPB")
    fye, accn = date(2025, 8, 3), "0000016732-25-000112"
    await _filing(db_session, CPB, accn, fye)
    db_session.add_all(
        [
            _fact(accn, "CommonStockSharesIssued", fye, 323_000_000, "cpb-issued"),
            _fact(accn, "TreasuryStockShares", fye, -25_000_000, "cpb-treasury",
                  dimensions={EQUITY: "us-gaap:TreasuryStockMember"}),
        ]
    )

    rows = await _canonical(db_session, CPB)

    assert len(rows) == 1
    assert Decimal(str(rows[2025].value)) == Decimal("298000000")


@requires_db
async def test_bce_fy2023_reads_its_40f_cover_count_dated_at_year_end(db_session) -> None:
    await _issuer(db_session, BCE, "BCE")
    fy2022, fy2023 = date(2022, 12, 31), date(2023, 12, 31)
    a2022, a2023 = "0001193125-23-050001", "0001193125-24-050002"
    await _filing(db_session, BCE, a2022, fy2022, form_type="40-F")
    await _filing(db_session, BCE, a2023, fy2023, form_type="40-F")
    db_session.add_all(
        [
            _fact(a2023, "EntityCommonStockSharesOutstanding", fy2023, 912_274_545, "bce-23", taxonomy="dei"),
            # FY2022's cover count dated at the FILING date, not the year end: out.
            _fact(a2022, "EntityCommonStockSharesOutstanding", date(2023, 1, 5), 911_982_866,
                  "bce-22-late", taxonomy="dei"),
            _fact(a2023, "WeightedAverageShares", fy2023, 912_000_000, "bce-wavg", taxonomy="ifrs-full"),
        ]
    )

    rows = await _canonical(db_session, BCE)

    assert set(rows) == {2023}
    assert Decimal(str(rows[2023].value)) == Decimal("912274545")


# --- AC 4: no year-end count, no share count --------------------------------


@requires_db
async def test_a_weighted_average_alone_resolves_no_share_count(db_session) -> None:
    await _issuer(db_session, CPB, "CPB")
    fye, accn = date(2016, 7, 31), "0000016732-16-000090"
    await _filing(db_session, CPB, accn, fye)
    db_session.add(_fact(accn, "WeightedAverageNumberOfSharesOutstandingBasic", fye, 309_000_000, "w"))
    # Issued without a treasury tag is not issued minus zero (AD-16).
    db_session.add(_fact(accn, "CommonStockSharesIssued", fye, 323_000_000, "i"))

    rows = await _canonical(db_session, CPB)

    assert rows == {}


@requires_db
async def test_a_10k_cover_count_is_never_a_source_even_at_year_end(db_session) -> None:
    await _issuer(db_session, KO, "KO")
    fye, accn = date(2020, 12, 31), "0000021344-21-000010"
    await _filing(db_session, KO, accn, fye)
    db_session.add(_fact(accn, "EntityCommonStockSharesOutstanding", fye, 4_290_000_000, "c", taxonomy="dei"))

    assert await _canonical(db_session, KO) == {}


# --- AC 5: the exception's boundary -----------------------------------------


@requires_db
@pytest.mark.parametrize(
    ("concept", "dimensions", "canonical"),
    [
        # A second axis makes it one class's count (NKE's shape), not the company's.
        (OUTSTANDING, {EQUITY: COMMON, CLASS: "us-gaap:CommonClassAMember"}, "shares_outstanding"),
        # A member the spec does not declare.
        (OUTSTANDING, {EQUITY: "us-gaap:AdditionalPaidInCapitalMember"}, "shares_outstanding"),
        # The right member on another axis.
        (OUTSTANDING, {"us-gaap:ConsolidationItemsAxis": COMMON}, "shares_outstanding"),
        # The right axis and member on a concept that is not a share count.
        ("StockholdersEquity", {EQUITY: COMMON}, "stockholders_equity"),
        ("Assets", {EQUITY: COMMON}, "total_assets"),
    ],
)
async def test_no_other_dimensioned_fact_is_ever_a_candidate(
    db_session, concept: str, dimensions: dict[str, str], canonical: str
) -> None:
    await _issuer(db_session, KO, "KO")
    fye, accn = date(2024, 12, 31), "0000021344-25-000010"
    await _filing(db_session, KO, accn, fye)
    db_session.add(_fact(accn, concept, fye, 1_000_000, "x", dimensions=dimensions))

    assert await _canonical(db_session, KO, canonical) == {}


@requires_db
async def test_the_plain_tag_outranks_the_equity_member_without_ambiguity(db_session) -> None:
    await _issuer(db_session, KO, "KO")
    fye, accn = date(2024, 12, 31), "0000021344-25-000010"
    await _filing(db_session, KO, accn, fye)
    db_session.add_all(
        [
            _fact(accn, OUTSTANDING, fye, 4_310_000_000, "plain"),
            _fact(accn, OUTSTANDING, fye, 4_309_000_000, "equity", dimensions={EQUITY: COMMON}),
        ]
    )

    rows = await _canonical(db_session, KO)

    assert Decimal(str(rows[2024].value)) == Decimal("4310000000")


@requires_db
async def test_an_equal_plain_count_supersedes_equity_component_provenance(db_session) -> None:
    await _issuer(db_session, KO, "KO")
    fye, accn = date(2024, 12, 31), "0000021344-25-000010"
    await _filing(db_session, KO, accn, fye)
    component = _fact(accn, OUTSTANDING, fye, 4_310_000_000, "equity", dimensions={EQUITY: COMMON})
    db_session.add(component)
    first = (await _canonical(db_session, KO))[2024]
    assert first.selected_from_raw_fact_id == component.id

    plain = _fact(accn, OUTSTANDING, fye, 4_310_000_000, "plain")
    db_session.add(plain)
    second = (await _canonical(db_session, KO))[2024]
    assert second.selected_from_raw_fact_id == plain.id
    assert first.superseded_by == second.id


@requires_db
async def test_an_equity_member_one_day_off_the_year_end_is_out(db_session) -> None:
    """A 52/53-week filer's next-year opening balance sits one day after the close."""
    await _issuer(db_session, CPB, "CPB")
    fye, accn = date(2025, 8, 3), "0000016732-25-000112"
    await _filing(db_session, CPB, accn, fye)
    db_session.add(_fact(accn, OUTSTANDING, date(2025, 8, 4), 298_000_000, "o", dimensions={EQUITY: COMMON}))

    assert await _canonical(db_session, CPB) == {}


@requires_db
@pytest.mark.parametrize("off_date_concept", [OUTSTANDING, "CommonStockSharesIssued", "TreasuryStockShares"])
async def test_plain_share_counts_one_day_after_the_close_are_out(db_session, off_date_concept: str) -> None:
    await _issuer(db_session, CPB, "CPB")
    fye, accn = date(2025, 8, 3), "0000016732-25-000112"
    await _filing(db_session, CPB, accn, fye)
    db_session.add(_fact(accn, off_date_concept, date(2025, 8, 4), 25_000_000, "opening"))
    if off_date_concept == "CommonStockSharesIssued":
        db_session.add(_fact(accn, "TreasuryStockShares", fye, 1_000_000, "closing-treasury"))
    elif off_date_concept == "TreasuryStockShares":
        db_session.add(_fact(accn, "CommonStockSharesIssued", fye, 323_000_000, "closing-issued"))

    assert await _canonical(db_session, CPB) == {}


@requires_db
async def test_cover_count_uses_the_year_end_of_its_own_report(db_session) -> None:
    await _issuer(db_session, BCE, "BCE")
    accn = "0001193125-20-050001"
    close = date(2019, 12, 31)
    await _filing(db_session, BCE, accn, date(2020, 2, 5), form_type="40-F")
    duration = _fact(accn, "Assets", close, 1_000_000, "statement")
    duration.period_start = date(2019, 1, 1)
    duration.unit = "CAD"
    duration.taxonomy = "ifrs-full"
    db_session.add_all([
        duration,
        _fact(accn, "EntityCommonStockSharesOutstanding", close, 900_000_000, "closing", taxonomy="dei"),
        _fact(accn, "EntityCommonStockSharesOutstanding", date(2018, 12, 31), 800_000_000, "old", taxonomy="dei"),
    ])

    rows = await _canonical(db_session, BCE)

    assert {year: row.value for year, row in rows.items()} == {2019: Decimal("900000000")}


@requires_db
async def test_40f_cover_count_yields_to_issued_minus_treasury_on_a_rerun(db_session) -> None:
    await _issuer(db_session, KO, "KO")
    fye, accn = date(2025, 12, 31), "0000021344-26-000012"
    await _filing(db_session, KO, accn, fye, form_type="40-F")
    db_session.add(_fact(accn, "EntityCommonStockSharesOutstanding", fye, 4_290_000_000, "cover", taxonomy="dei"))
    first = (await _canonical(db_session, KO))[2025]
    assert first.value == Decimal("4290000000")

    db_session.add_all([
        _fact(accn, "CommonStockSharesIssued", fye, 7_040_000_000, "issued"),
        _fact(accn, "TreasuryStockShares", fye, 2_738_000_000, "treasury"),
    ])
    second = (await _canonical(db_session, KO))[2025]
    assert second.value == Decimal("4302000000")
    assert second.derivation == "shares_issued_minus_treasury"
    assert first.superseded
    assert first.superseded_by == second.id

    counts = await canonicalize_issuer(db_session, KO)
    assert counts["canonical_facts_added"] == 0
    assert counts["canonical_facts_superseded"] == 0
    assert counts["derived_facts_added"] == 0


@requires_db
@pytest.mark.parametrize("different_close", [False, True])
async def test_share_derivation_requires_compatible_year_end_operands(db_session, different_close: bool) -> None:
    await _issuer(db_session, KO, "KO")
    accn, fye = "0000021344-26-000012", date(2025, 12, 31)
    await _filing(db_session, KO, accn, fye)
    treasury_accn, treasury_end = accn, fye
    if different_close:
        treasury_accn, treasury_end = "0000021344-25-000012", date(2025, 6, 30)
        await _filing(db_session, KO, treasury_accn, treasury_end, form_type="40-F")
    db_session.add_all([
        _fact(accn, "CommonStockSharesIssued", fye, 100, "issued"),
        _fact(treasury_accn, "TreasuryStockShares", treasury_end, 25 if different_close else 125, "treasury"),
    ])

    assert await _canonical(db_session, KO) == {}


@requires_db
async def test_a_later_reports_split_restated_equity_balance_is_never_a_count(db_session) -> None:
    """Decision 8, from the dev run: SHOP's FY2024 10-K carries the 2021-12-31 equity
    balance restated for the June 2022 10-for-1 split, 1,258,971,590, while the
    FY2021 close it would be multiplied by is the pre-split $1,377.39. Only the
    report OF a year gives that year's count, so FY2021 and FY2023 have none."""
    await _issuer(db_session, SHOP, "SHOP")
    a2021, fy2021 = "0001594805-22-000006", date(2021, 12, 31)
    a2024, fy2024 = "0001594805-25-000012", date(2024, 12, 31)
    await _filing(db_session, SHOP, a2021, fy2021)  # its own report: no count tagged
    await _filing(db_session, SHOP, a2024, fy2024)
    db_session.add_all(
        [
            _fact(a2024, OUTSTANDING, fy2024, 1_294_580_140, "y24", dimensions={EQUITY: COMMON}),
            _fact(a2024, OUTSTANDING, date(2023, 12, 31), 1_286_570_294, "y23", dimensions={EQUITY: COMMON}),
            _fact(a2024, OUTSTANDING, fy2021, 1_258_971_590, "y21-restated", dimensions={EQUITY: COMMON}),
        ]
    )

    rows = await _canonical(db_session, SHOP)

    assert {year: Decimal(str(r.value)) for year, r in rows.items()} == {2024: Decimal("1294580140")}


@requires_db
async def test_issued_and_treasury_count_only_from_the_years_own_report(db_session) -> None:
    """KO FY2008's issued and treasury counts are tagged only as the FY2009 10-K's
    comparatives (FY2009 10-K, 0001047469-10-001476: 3,519,000,000 - 1,207,000,000),
    so FY2008 derives nothing; FY2009 derives from its own report:
    3,520,000,000 - 1,217,000,000 = 2,303,000,000."""
    await _issuer(db_session, KO, "KO")
    fy2008, fy2009, a2009 = date(2008, 12, 31), date(2009, 12, 31), "0001047469-10-001476"
    await _filing(db_session, KO, a2009, fy2009)  # KO's FY2008 10-K predates its XBRL
    db_session.add_all(
        [
            _fact(a2009, "CommonStockSharesIssued", fy2009, 3_520_000_000, "i09"),
            _fact(a2009, "TreasuryStockShares", fy2009, 1_217_000_000, "t09"),
            _fact(a2009, "CommonStockSharesIssued", fy2008, 3_519_000_000, "i08"),
            _fact(a2009, "TreasuryStockShares", fy2008, 1_207_000_000, "t08"),
        ]
    )

    rows = await _canonical(db_session, KO)

    assert {year: Decimal(str(r.value)) for year, r in rows.items()} == {2009: Decimal("2303000000")}
    assert rows[2009].derivation == "shares_issued_minus_treasury"


@requires_db
async def test_a_later_reports_plain_count_still_fills_a_year_without_its_own(db_session) -> None:
    """Decision 8 is limited to the sources Ops 38 added: the plain tag, a source
    since v1, keeps AD-3 rule 1's lower tier (MSFT FY2007-09 read from the FY2010
    10-K). Widening it would remove counts no split touched; Ops 39a owns the basis."""
    await _issuer(db_session, KO, "KO")
    a2024 = "0000021344-25-000010"
    await _filing(db_session, KO, a2024, date(2024, 12, 31))
    db_session.add(_fact(a2024, OUTSTANDING, date(2023, 12, 31), 4_308_000_000, "plain-23"))

    rows = await _canonical(db_session, KO)

    assert Decimal(str(rows[2023].value)) == Decimal("4308000000")


@requires_db
async def test_a_comparative_statement_identifies_the_actual_52_week_close(db_session) -> None:
    await _issuer(db_session, KO, "KO")
    accn = "0000021344-25-000010"
    await _filing(db_session, KO, accn, date(2024, 9, 28))
    comparative_end = date(2023, 9, 30)
    duration = _fact(accn, "Revenues", comparative_end, 1_000_000, "annual-revenue")
    duration.period_start = date(2022, 10, 2)
    duration.unit = "USD"
    db_session.add_all([
        duration,
        _fact(accn, OUTSTANDING, comparative_end, 4_308_000_000, "comparative-close"),
        _fact(accn, OUTSTANDING, date(2023, 9, 28), 4_309_000_000, "off-date"),
    ])

    rows = await _canonical(db_session, KO)

    assert {year: row.value for year, row in rows.items()} == {2023: Decimal("4308000000")}


@requires_db
async def test_the_audit_projection_holds_both_rows_for_one_tag(db_session) -> None:
    await seed_concept_mappings(db_session)
    rows = (
        await db_session.execute(
            select(ConceptMapping.axis, ConceptMapping.priority).where(
                ConceptMapping.canonical_concept == "shares_outstanding",
                ConceptMapping.source_concept == OUTSTANDING,
            )
        )
    ).all()
    assert sorted(rows, key=lambda r: r.priority) == [(None, 0), (EQUITY, 1)]


# --- AC 5: the loader keeps the exception narrow -----------------------------


def _spec(tmp_path, monkeypatch, concepts: dict, taxonomy: str = "us-gaap") -> str:
    (tmp_path / "x_v1.yaml").write_text(
        yaml.safe_dump({"taxonomy": taxonomy, "spec_version": "x_v1", "concepts": concepts})
    )
    monkeypatch.setattr("canonicalization.mappings.engine.SPECS_DIR", tmp_path)
    return "x_v1"


@pytest.mark.parametrize(
    ("concepts", "taxonomy", "message"),
    [
        (
            {"stockholders_equity": {"sources": [
                {"concept": "StockholdersEquity"},
                {"concept": "StockholdersEquity", "equity_component": COMMON},
            ]}},
            "us-gaap",
            "only share counts",
        ),
        (
            {"shares_outstanding": {"sources": [
                {"concept": OUTSTANDING},
                {"concept": OUTSTANDING, "equity_component": "us-gaap:RetainedEarningsMember"},
            ]}},
            "us-gaap",
            "not one of the admitted members",
        ),
        (
            {"shares_outstanding": {"sources": [
                {"concept": OUTSTANDING, "equity_component": COMMON},
                {"concept": OUTSTANDING},
            ]}},
            "us-gaap",
            "must follow the undimensioned source",
        ),
        (
            {"shares_outstanding": {"sources": [
                {"concept": "NumberOfSharesOutstanding"},
                {"concept": "NumberOfSharesOutstanding", "equity_component": COMMON},
            ]}},
            "ifrs-full",
            "us-gaap axis",
        ),
    ],
)
def test_the_loader_rejects_any_wider_exception(tmp_path, monkeypatch, concepts, taxonomy, message) -> None:
    with pytest.raises(ValueError, match=message):
        _load_taxonomy_rules(_spec(tmp_path, monkeypatch, concepts, taxonomy))


def test_every_share_count_source_ops38_added_reads_only_its_years_own_report() -> None:
    """Decision 8, on the live spec: the equity-component sources imply it, the plain
    issued and treasury sources declare it, and the plain outstanding tag (a source
    since v1) does not carry it."""
    rules = [
        r for r in _load_taxonomy_rules("us-gaap_v22")
        if r.canonical_concept in ("shares_outstanding", "shares_issued", "treasury_shares")
    ]
    own_only = {(r.source_concept, r.equity_component) for r in rules if r.originally_filed_only}
    assert own_only == {
        (OUTSTANDING, COMMON),
        ("CommonStockSharesIssued", None),
        ("TreasuryStockShares", None),
        ("TreasuryStockCommonShares", None),
        ("TreasuryStockShares", "us-gaap:TreasuryStockMember"),
        ("TreasuryStockCommonShares", "us-gaap:TreasuryStockCommonMember"),
    }
    assert [r.originally_filed_only for r in rules if (r.source_concept, r.equity_component) == (OUTSTANDING, None)] == [False]
