"""Story 13.7b: the Acquired Brands payload (ACs 1, 4, 7, 9).

Rows are seeded with the kinds and versions the pipeline actually stores. A row with no
source fact is deliberately uncited: it proves an uncited value is withheld, and the
cited path is covered by the QSR fixture shared with 13.7a.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

import api.acquired_brands as acquired
from api.acquired_brands import acquired_brands_for_issuer
from app.models import BrandFigure, IssuerSegmentKind
from brands.coverage import BrandAbsence
from canonicalization.mappings import MAPPING_VERSION
from tests.conftest import requires_db
from tests.test_brand_figures import CPB, QSR, SEGMENT_AXIS, ZTS, _issuer
from tests.test_member_provenance import _seed

CLASS = "us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis"
OTEX, KO = "0001002638", "0000021344"


def _row(cik, key, kind, year, **changes) -> BrandFigure:
    values = dict(
        issuer_cik=cik, brand_key=key, figure="carrying_value", fiscal_year=year,
        formula_version="brand_carrying_value_v1", mapping_version=MAPPING_VERSION, kind=kind,
        source_axis=CLASS, basis="carrying_value", status="ok", caveats=[],
        period_end=date(year, 8, 1), value=Decimal("100000000"), unit="USD", source_member_fact_id=None,
    )
    values.update(changes)
    return BrandFigure(**values)


def _impairment(cik, key, kind, year, level, reason) -> BrandFigure:
    return _row(
        cik, key, kind, year, figure="impairment", formula_version="brand_impairment_v2", level=level,
        basis=None, status="insufficient_data", value=None, unit=None, period_end=None, reason=reason,
    )


@requires_db
async def test_a_cited_qsr_brand_with_a_filer_level_impairment(db_session) -> None:
    _, fact = await _seed(db_session)
    db_session.add_all([
        _row(QSR, "tim_hortons", "named_brand", 2025, source_axis=SEGMENT_AXIS, period_end=date(2025, 12, 31),
             value=Decimal("6224000000"), source_member_fact_id=fact.id),
        _impairment(QSR, "tim_hortons", "named_brand", 2025, "filer_only",
                    "impairment_reported_only_at_filer_level"),
        IssuerSegmentKind(issuer_cik=QSR, kind_version="segment_kinds_v1", status="ok", kind="brand",
                          note="Burger King, Tim Hortons, Popeyes and Firehouse Subs."),
    ])
    await db_session.flush()

    out = await acquired_brands_for_issuer(db_session, QSR)

    assert (out.status, out.segment_kind, out.latest_fiscal_year, out.latest_period_end) == (
        "ok", "brand", 2025, "2025-12-31")
    [tim] = out.brands
    assert (tim.key, tim.label, tim.kind, tim.impairment_level) == (
        "tim_hortons", "Tim Hortons", "named_brand", "filer_only")
    [year] = tim.years
    assert year.carrying.value == 6224000000.0
    assert year.carrying.provenance.member.member == "qsr:TimHortonsMember"
    assert year.carrying.provenance.accession_number == "0001618756-26-000017"
    assert (year.impairment.value, year.impairment.reason) == (None, "impairment_reported_only_at_filer_level")
    assert (out.filer_total, out.residual, out.disclosure) == (None, None, None)


@requires_db
async def test_an_uncited_value_is_withheld_and_caveats_and_basis_are_kept(db_session) -> None:
    await _issuer(db_session, CPB, "CPB")
    db_session.add_all([
        _row(CPB, "raos", "named_brand", 2023, value=Decimal("0"), caveats=["pre_acquisition_comparative"]),
        _row(CPB, "pop_secret", "named_brand", 2024, basis="nonrecurring_fair_value"),
    ])
    await db_session.flush()

    out = None
    failure = None
    try:
        out = await acquired_brands_for_issuer(db_session, CPB)
    except ValidationError as error:
        failure = type(error).__name__
    assert failure is None, f"An uncited input must produce a valid absence payload, got {failure}"

    by_key = {s.key: s for s in out.brands}
    raos, pop = by_key["raos"].years[0], by_key["pop_secret"].years[0]
    assert (raos.carrying.value, raos.carrying.reason) == (None, "provenance_unresolvable")
    assert raos.caveats == ["pre_acquisition_comparative"]
    assert (pop.basis, pop.carrying.value) == ("nonrecurring_fair_value", None)


@requires_db
async def test_only_the_current_versions_are_read(db_session) -> None:
    await _issuer(db_session, CPB, "CPB")
    db_session.add_all([
        _row(CPB, "pace", "named_brand", 2025),
        _row(CPB, "pace", "named_brand", 2024, formula_version="brand_carrying_value_v0"),
        _row(CPB, "pace", "named_brand", 2023, mapping_version="concepts_v1"),
        _row(CPB, "pace", "named_brand", 2022, figure="impairment", formula_version="brand_impairment_v1",
             status="insufficient_data", value=None, reason="old", basis=None),
    ])
    await db_session.flush()

    out = await acquired_brands_for_issuer(db_session, CPB)

    assert [y.fiscal_year for y in out.brands[0].years] == [2025]


@requires_db
async def test_named_brands_keep_the_filer_total_residual_and_disclosure_apart(db_session) -> None:
    await _issuer(db_session, CPB, "CPB")
    db_session.add_all([
        _row(CPB, "raos", "named_brand", 2025),
        _row(CPB, "all_trademarks", "aggregate", 2025),
        _row(CPB, "other_trade_names", "residual", 2025),
        _row(CPB, "within_ten_percent_coverage", "disclosure", 2026,
             figure="ten_percent_or_less_disclosure", formula_version="brand_ten_percent_disclosure_v1",
             caveats=["filer_defined_threshold"]),
        _impairment(CPB, "late_july", "named_brand", 2025, "brand", "no_impairment_disclosed_for_brand"),
    ])
    await db_session.flush()

    out = await acquired_brands_for_issuer(db_session, CPB)

    assert [s.label for s in out.brands] == ["Late July", "Rao's"]
    assert out.brands[0].years[0].carrying is None  # an impairment row with no carrying value
    assert out.filer_total.label == "All trademarks (filer's total)"
    assert out.residual.label == "Other trade names"
    assert out.disclosure.label == "Trade names within 10% of impairment"
    assert out.disclosure.years[0].caveats == ["filer_defined_threshold"]
    # The disclosure's later year does not move the brands' latest year.
    assert out.latest_fiscal_year == 2025


@requires_db
async def test_a_filer_naming_no_brand_shows_its_aggregate_as_its_one_row(db_session) -> None:
    await _issuer(db_session, ZTS, "ZTS")
    db_session.add(_row(ZTS, "brands", "aggregate", 2025))
    await db_session.flush()

    out = await acquired_brands_for_issuer(db_session, ZTS)

    assert [(s.label, s.kind) for s in out.brands] == [("Brands", "aggregate")]
    assert out.filer_total is None


@requires_db
@pytest.mark.parametrize(("cik", "reason"), [(OTEX, "no_brand_intangibles"), (KO, "not_reviewed")])
async def test_no_rows_means_the_declared_reason(db_session, cik, reason) -> None:
    out = await acquired_brands_for_issuer(db_session, cik)
    assert (out.status, out.reason_code, out.brands) == ("insufficient_data", reason, [])
    assert out.reason_note


@requires_db
async def test_rows_win_over_a_declared_absence(db_session, monkeypatch) -> None:
    declared = {QSR: BrandAbsence("no_brand_intangibles", "Declared absent.")}
    monkeypatch.setattr(acquired, "BRAND_COVERAGE", replace(acquired.BRAND_COVERAGE, filers=declared))
    assert acquired.BRAND_COVERAGE.absence_for(QSR).reason_code == "no_brand_intangibles"
    await _issuer(db_session, QSR, "QSR")
    db_session.add(_row(QSR, "popeyes", "named_brand", 2025, source_axis=SEGMENT_AXIS))
    await db_session.flush()

    out = await acquired_brands_for_issuer(db_session, QSR)

    assert (out.status, out.reason_code, [s.label for s in out.brands]) == (
        "ok", None, ["Popeyes Louisiana Kitchen"])
