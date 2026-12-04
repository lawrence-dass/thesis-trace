"""A per-brand or per-segment figure cites its filed fact, or shows no value (Story 13.7a).

Expectations are literals. Every DB test asserts it seeded the rows it then reads
(a_vacuous_test_can_pass_a_mutation_audit).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from api.member_provenance import (
    UNRESOLVABLE,
    brand_figure_citation,
    member_figure_out,
    segment_payload_citation,
)
from api.schemas import MemberCitation, MemberFigureOut, Provenance
from app.models import BrandFigure, CanonicalMemberFact, RawFact, SegmentPayload
from canonicalization.mappings import MAPPING_VERSION
from tests.conftest import requires_db
from tests.test_brand_figures import CLASS_AXIS, QSR, SEGMENT_AXIS, _filing, _issuer

ACCN = "0001618756-26-000017"
CONCEPT = "IndefiniteLivedIntangibleAssetsExcludingGoodwill"
QSR_CONTEXT = {SEGMENT_AXIS: "qsr:TimHortonsMember", CLASS_AXIS: "us-gaap:TradeNamesMember"}
END = date(2025, 12, 31)
VALUE = Decimal("6224000000")


async def _seed(db_session, *, dimensions=None, raw_changes=None, fact_changes=None):
    """QSR's Tim Hortons FY2025 trade names, shaped as stored on dev (2026-12-03)."""
    dimensions = dict(QSR_CONTEXT if dimensions is None else dimensions)
    raw_changes, fact_changes = raw_changes or {}, fact_changes or {}
    await _issuer(db_session, QSR, "QSR")
    await _filing(db_session, QSR, ACCN, 2025)
    # A corruption that points elsewhere needs that elsewhere to exist (foreign keys).
    if fact_changes.get("issuer_cik"):
        await _issuer(db_session, fact_changes["issuer_cik"], "OTHER")
    if raw_changes.get("accession_number"):
        await _filing(db_session, QSR, raw_changes["accession_number"], 2024)
    raw = RawFact(
        accession_number=ACCN, taxonomy="us-gaap", concept=CONCEPT, unit="USD",
        period_end=END, value=VALUE, dimensions=dict(dimensions), source="inline_xbrl",
        content_hash="h" * 64,
    )
    for column, value in raw_changes.items():
        setattr(raw, column, value)
    db_session.add(raw)
    await db_session.flush()
    fact = CanonicalMemberFact(
        issuer_cik=QSR, accession_number=ACCN, canonical_concept="brand_intangible_carrying_value",
        member_key="tim_hortons", member_as_filed="us-gaap:TradeNamesMember", axis_as_filed=CLASS_AXIS,
        dimensions=dict(dimensions), context_key={}, fiscal_year=2025, period_end=END, value=VALUE,
        unit="USD", mapping_version=MAPPING_VERSION, selected_from_raw_fact_id=raw.id,
    )
    for column, value in fact_changes.items():  # after the default, so it can override it
        setattr(fact, column, value)
    db_session.add(fact)
    await db_session.flush()
    return raw, fact


def _brand(fact, **changes) -> BrandFigure:
    values = dict(
        issuer_cik=QSR, brand_key="tim_hortons", figure="carrying_value", fiscal_year=2025,
        formula_version="brand_carrying_value_v1", mapping_version=MAPPING_VERSION, kind="brand",
        source_axis=SEGMENT_AXIS, status="ok", caveats=[], period_end=END, value=VALUE, unit="USD",
        source_member_fact_id=fact.id,
    )
    values.update(changes)
    return BrandFigure(**values)


def _segment(fact, **changes) -> SegmentPayload:
    values = dict(
        issuer_cik=QSR, axis=SEGMENT_AXIS, member_key="tim_hortons", canonical_concept="segment_revenue",
        fiscal_year=2025, mapping_version=MAPPING_VERSION, status="ok", period_end=END, value=VALUE,
        unit="USD", source_member_fact_id=fact.id, accession_number=ACCN,
        member_as_filed="us-gaap:TradeNamesMember",
    )
    values.update(changes)
    return SegmentPayload(**values)


# --- the schema ------------------------------------------------------------------


def test_member_citation_must_name_the_fact_s_member_on_its_axis() -> None:
    MemberCitation(xbrl_concept="us-gaap:X", axis=SEGMENT_AXIS, member="qsr:TimHortonsMember",
                   dimensions=QSR_CONTEXT)
    with pytest.raises(ValidationError, match="not the fact's member"):
        MemberCitation(xbrl_concept="us-gaap:X", axis=SEGMENT_AXIS, member="us-gaap:TradeNamesMember",
                       dimensions=QSR_CONTEXT)


def test_existing_provenance_gains_one_null_key() -> None:
    p = Provenance(accession_number="a", canonical_concept="revenue", fiscal_year=2025, period_end=None)
    assert p.model_dump() == {
        "accession_number": "a", "canonical_concept": "revenue", "fiscal_year": 2025,
        "period_end": None, "source_filing_form": None, "derivation": None, "member": None,
    }


def test_a_value_without_a_member_citation_cannot_be_built() -> None:
    scalar = Provenance(accession_number="a", canonical_concept="c", fiscal_year=2025, period_end=None)
    for provenance in (None, scalar):
        with pytest.raises(ValidationError, match="member-level provenance"):
            MemberFigureOut(value=1.0, provenance=provenance)
    with pytest.raises(ValidationError, match="must say why"):
        MemberFigureOut(value=None)
    assert MemberFigureOut(value=None, reason="x").value is None


# --- the builders ------------------------------------------------------------------


@requires_db
async def test_a_qsr_brand_cites_its_brand_not_its_class_member(db_session) -> None:
    _, fact = await _seed(db_session)
    row = _brand(fact)
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None

    provenance = await brand_figure_citation(db_session, row)
    assert provenance is not None
    assert provenance.model_dump() == {
        "accession_number": "0001618756-26-000017",
        "canonical_concept": "brand_intangible_carrying_value",
        "fiscal_year": 2025,
        "period_end": "2025-12-31",
        "source_filing_form": None,
        "derivation": None,
        "member": {
            "xbrl_concept": "us-gaap:IndefiniteLivedIntangibleAssetsExcludingGoodwill",
            "axis": "us-gaap:StatementBusinessSegmentsAxis",
            "member": "qsr:TimHortonsMember",
            "dimensions": {
                "us-gaap:StatementBusinessSegmentsAxis": "qsr:TimHortonsMember",
                "us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis": "us-gaap:TradeNamesMember",
            },
        },
    }
    out = await member_figure_out(db_session, row)
    assert (out.value, out.unit, out.reason) == (6224000000.0, "USD", None)
    assert out.provenance == provenance


@requires_db
async def test_a_segment_figure_cites_its_fact_and_must_agree_with_its_own_copy(db_session) -> None:
    _, fact = await _seed(db_session)
    rows = [_segment(fact), _segment(fact, member_key="x", accession_number=None),
            _segment(fact, member_key="y", member_as_filed="qsr:TimHortonsMember")]
    db_session.add_all(rows)
    await db_session.flush()
    assert len(rows) == 3

    honest = await segment_payload_citation(db_session, rows[0])
    assert honest is not None
    assert (honest.accession_number, honest.member.axis, honest.member.member) == (
        "0001618756-26-000017", "us-gaap:StatementBusinessSegmentsAxis", "qsr:TimHortonsMember",
    )
    for wrong in rows[1:]:
        assert await segment_payload_citation(db_session, wrong) is None
        out = await member_figure_out(db_session, wrong)
        assert (out.value, out.reason, out.provenance) == (None, UNRESOLVABLE, None)


@pytest.mark.parametrize(
    "name, seed, row_changes",
    [
        ("no source id", {}, {"source_member_fact_id": None}),
        ("issuer differs", {"fact_changes": {"issuer_cik": "0000016732"}}, {}),
        ("period differs", {}, {"period_end": date(2024, 12, 31)}),
        ("value differs", {}, {"value": VALUE + 1}),
        ("unit differs", {}, {"unit": "CAD"}),
        ("canonical unit differs", {"fact_changes": {"unit": "CAD"}}, {}),
        ("raw unit differs", {"raw_changes": {"unit": "CAD"}}, {}),
        ("fiscal year differs", {}, {"fiscal_year": 2024}),
        ("axis not in the context", {"dimensions": {CLASS_AXIS: "us-gaap:TradeNamesMember"}}, {}),
        ("raw accession differs", {"raw_changes": {"accession_number": "0001618756-25-000001"}}, {}),
        ("raw period differs", {"raw_changes": {"period_end": date(2024, 12, 31)}}, {}),
        ("raw value differs", {"raw_changes": {"value": VALUE + 1}}, {}),
        ("raw dimensions differ", {"raw_changes": {"dimensions": {SEGMENT_AXIS: "qsr:BurgerKingMember"}}}, {}),
        ("no raw fact", {"fact_changes": {"selected_from_raw_fact_id": None}}, {}),
    ],
)
@requires_db
async def test_a_broken_link_means_no_citation_and_no_value(db_session, name, seed, row_changes) -> None:
    _, fact = await _seed(db_session, **seed)
    row = _brand(fact, **row_changes)
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None, name

    assert await brand_figure_citation(db_session, row) is None, name
    out = await member_figure_out(db_session, row)
    assert (out.value, out.reason, out.provenance) == (None, UNRESOLVABLE, None), name


@requires_db
async def test_an_insufficient_row_keeps_its_own_reason_and_no_citation(db_session) -> None:
    _, fact = await _seed(db_session)
    row = _brand(fact, figure="impairment", status="insufficient_data", value=None, unit=None,
                 period_end=None, source_member_fact_id=None,
                 reason="impairment_reported_only_at_filer_level")
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None
    out = await member_figure_out(db_session, row)
    assert (out.value, out.reason, out.provenance) == (None, "impairment_reported_only_at_filer_level", None)
