"""A per-brand or per-segment figure cites its filed fact, or shows no value (Story 13.7a).

Expectations are literals. Every DB test asserts it seeded the rows it then reads
(a_vacuous_test_can_pass_a_mutation_audit).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from api.member_provenance import (
    brand_figure_citation,
    member_figure_out,
    segment_payload_citation,
)
from api.schemas import ChangeProvenance, MemberCitation, MemberFigureOut, Provenance
from app.models import BrandFigure, CanonicalMemberFact, RawFact, SegmentPayload
from canonicalization.mappings import MAPPING_VERSION
from tests.conftest import requires_db
from tests.test_brand_figures import CLASS_AXIS, CPB, QSR, SEGMENT_AXIS, _filing, _issuer

ACCN = "0001618756-26-000017"
CONCEPT = "IndefiniteLivedIntangibleAssetsExcludingGoodwill"
QSR_CONTEXT = {SEGMENT_AXIS: "qsr:TimHortonsMember", CLASS_AXIS: "us-gaap:TradeNamesMember"}
END = date(2025, 12, 31)
VALUE = Decimal("6224000000")
SEGMENT_ACCN = "0000016732-25-000112"
SEGMENT_CONTEXT = {SEGMENT_AXIS: "cpb:MealsBeveragesMember"}
SEGMENT_END = date(2025, 8, 3)
SEGMENT_VALUE = Decimal("6050000000")


async def _seed(db_session, *, segment=False, dimensions=None, raw_changes=None, fact_changes=None):
    """QSR trade names or CPB segment revenue, with their actual canonical shapes."""
    cik, ticker, accession, end, value, concept, canonical, member_key, mapped_axis, as_filed = (
        (CPB, "CPB", SEGMENT_ACCN, SEGMENT_END, SEGMENT_VALUE, "Revenues", "segment_revenue",
         "meals_beverages", SEGMENT_AXIS, "cpb:MealsBeveragesMember") if segment else
        (QSR, "QSR", ACCN, END, VALUE, CONCEPT, "brand_intangible_carrying_value",
         "trade_names", CLASS_AXIS, "us-gaap:TradeNamesMember")
    )
    dimensions = dict((SEGMENT_CONTEXT if segment else QSR_CONTEXT) if dimensions is None else dimensions)
    raw_changes, fact_changes = raw_changes or {}, fact_changes or {}
    await _issuer(db_session, cik, ticker)
    await _filing(db_session, cik, accession, 2025)
    # A corruption that points elsewhere needs that elsewhere to exist (foreign keys).
    if fact_changes.get("issuer_cik"):
        await _issuer(db_session, fact_changes["issuer_cik"], "OTHER")
    if raw_changes.get("accession_number"):
        await _filing(db_session, cik, raw_changes["accession_number"], 2024)
    raw = RawFact(
        accession_number=accession, taxonomy="us-gaap", concept=concept, unit="USD",
        period_end=end, value=value, dimensions=dict(dimensions), source="inline_xbrl",
        content_hash="h" * 64,
    )
    for column, replacement in raw_changes.items():
        setattr(raw, column, replacement)
    db_session.add(raw)
    await db_session.flush()
    fact = CanonicalMemberFact(
        issuer_cik=cik, accession_number=accession, canonical_concept=canonical,
        member_key=member_key, member_as_filed=as_filed, axis_as_filed=mapped_axis,
        dimensions=dict(dimensions), context_key={**dimensions, mapped_axis: member_key},
        fiscal_year=2025, period_end=end, value=value,
        unit="USD", mapping_version=MAPPING_VERSION, selected_from_raw_fact_id=raw.id,
    )
    for column, replacement in fact_changes.items():  # after the default, so it can override it
        setattr(fact, column, replacement)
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
        issuer_cik=CPB, axis=SEGMENT_AXIS, member_key="meals_beverages", canonical_concept="segment_revenue",
        fiscal_year=2025, mapping_version=MAPPING_VERSION, status="ok", period_end=SEGMENT_END,
        value=SEGMENT_VALUE, unit="USD", source_member_fact_id=fact.id, accession_number=SEGMENT_ACCN,
        member_as_filed="cpb:MealsBeveragesMember",
    )
    values.update(changes)
    return SegmentPayload(**values)


async def _assert_unresolvable(session, row, builder) -> None:
    failure = None
    try:
        citation = await builder(session, row)
        out = await member_figure_out(session, row)
    except Exception as exc:
        failure = type(exc).__name__
    assert failure is None, f"a broken link must yield an absence, not raise {failure}"
    assert citation is None
    assert (out.value, out.reason, out.provenance) == (None, "provenance_unresolvable", None)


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


def test_change_provenance_keeps_its_original_shape() -> None:
    p = ChangeProvenance(accession_number="a", canonical_concept="revenue", fiscal_year=2025,
                         period_end="2025-12-31")
    assert p.model_dump() == {
        "accession_number": "a", "canonical_concept": "revenue", "fiscal_year": 2025,
        "period_end": "2025-12-31", "source_filing_form": None, "derivation": None,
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
    _, fact = await _seed(db_session, segment=True)
    row = _segment(fact)
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None

    honest = await segment_payload_citation(db_session, row)
    assert honest is not None
    assert (honest.accession_number, honest.member.axis, honest.member.member) == (
        "0000016732-25-000112", "us-gaap:StatementBusinessSegmentsAxis", "cpb:MealsBeveragesMember",
    )
    out = await member_figure_out(db_session, row)
    assert (out.value, out.unit, out.provenance.canonical_concept) == (6050000000.0, "USD", "segment_revenue")
    for field, wrong in (("accession_number", None), ("member_as_filed", "cpb:SnacksMember")):
        original = getattr(row, field)
        setattr(row, field, wrong)
        await db_session.flush()
        assert await segment_payload_citation(db_session, row) is None
        out = await member_figure_out(db_session, row)
        assert (out.value, out.reason, out.provenance) == (None, "provenance_unresolvable", None)
        setattr(row, field, original)
        await db_session.flush()


@pytest.mark.parametrize(
    "name, seed, row_changes",
    [
        ("no source id", {}, {"source_member_fact_id": None}),
        ("issuer differs", {"fact_changes": {"issuer_cik": "0000016732"}}, {}),
        ("issuer differs on a declared brand", {"dimensions": {CLASS_AXIS: "cpb:TrademarksKettleBrandMember"},
          "fact_changes": {"issuer_cik": CPB, "member_key": "kettle",
                           "member_as_filed": "cpb:TrademarksKettleBrandMember",
                           "context_key": {CLASS_AXIS: "kettle"}}},
         {"brand_key": "kettle", "source_axis": CLASS_AXIS}),
        ("period differs", {}, {"period_end": date(2024, 12, 31)}),
        ("value differs", {}, {"value": VALUE + 1}),
        ("unit differs", {}, {"unit": "CAD"}),
        ("canonical unit differs", {"fact_changes": {"unit": "CAD"}}, {}),
        ("raw unit differs", {"raw_changes": {"unit": "CAD"}}, {}),
        ("fiscal year differs", {}, {"fiscal_year": 2024}),
        ("another brand", {}, {"brand_key": "burger_king"}),
        ("wrong identity axis", {}, {"source_axis": CLASS_AXIS}),
        ("wrong figure", {}, {"figure": "impairment"}),
        ("wrong measurement", {}, {"figure": "impairment", "formula_version": "brand_impairment_v2"}),
        ("unknown formula", {}, {"formula_version": "missing_review_spec"}),
        ("normalized context differs", {"fact_changes": {"context_key": {
            CLASS_AXIS: "trade_names", SEGMENT_AXIS: "qsr:BurgerKingMember",
        }}}, {"brand_key": "burger_king"}),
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

    await _assert_unresolvable(db_session, row, brand_figure_citation)


@pytest.mark.parametrize("changes", [
    {"member_key": "snacks"}, {"canonical_concept": "segment_operating_income"}, {"axis": CLASS_AXIS},
])
@requires_db
async def test_a_segment_must_match_the_sources_member_and_measure(db_session, changes) -> None:
    _, fact = await _seed(db_session, segment=True)
    row = _segment(fact, **changes)
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None
    assert await segment_payload_citation(db_session, row) is None
    out = await member_figure_out(db_session, row)
    assert (out.value, out.reason, out.provenance) == (None, "provenance_unresolvable", None)


@requires_db
async def test_the_filing_must_belong_to_the_figure_issuer(db_session) -> None:
    raw, fact = await _seed(db_session)
    await _issuer(db_session, CPB, "CPB")
    await _filing(db_session, CPB, SEGMENT_ACCN, 2025)
    raw.accession_number = fact.accession_number = SEGMENT_ACCN
    row = _brand(fact)
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None
    assert await brand_figure_citation(db_session, row) is None
    out = await member_figure_out(db_session, row)
    assert (out.value, out.reason, out.provenance) == (None, "provenance_unresolvable", None)


@pytest.mark.parametrize("case", ["historical", "superseded", "qualified", "comparative", "zero"])
@requires_db
async def test_valid_contexts_and_historical_sources_are_not_withheld(db_session, case) -> None:
    seed, changes = {}, {}
    dimensions = dict(QSR_CONTEXT)
    if case == "historical":
        seed = {"fact_changes": {"mapping_version": "concepts_v19"}}
        changes = {"mapping_version": "concepts_v19"}
    elif case == "superseded":
        seed = {"fact_changes": {"superseded": True}}
    elif case == "qualified":
        dimensions["us-gaap:FairValueByMeasurementFrequencyAxis"] = "us-gaap:FairValueMeasurementsNonrecurringMember"
        seed = {"dimensions": dimensions}
    elif case == "comparative":
        end = date(2024, 12, 31)
        seed = {"raw_changes": {"period_end": end}, "fact_changes": {"period_end": end, "fiscal_year": 2024}}
        changes = {"period_end": end, "fiscal_year": 2024}
    else:
        seed = {"raw_changes": {"value": Decimal("0")}, "fact_changes": {"value": Decimal("0")}}
        changes = {"value": Decimal("0")}
    _, fact = await _seed(db_session, **seed)
    row = _brand(fact, **changes)
    db_session.add(row)
    await db_session.flush()
    assert row.id is not None
    out = await member_figure_out(db_session, row)
    assert (out.value, out.unit, out.reason) == ((0.0 if case == "zero" else 6224000000.0), "USD", None)
    assert out.provenance is not None
    assert out.provenance.member.member == "qsr:TimHortonsMember"
    assert out.provenance.member.dimensions == dimensions


@pytest.mark.parametrize("store", ["brand", "segment"])
@pytest.mark.parametrize("missing", ["member", "raw", "filing"])
async def test_a_missing_lookup_is_an_absence_not_an_exception(store, missing) -> None:
    """Exercise non-null dangling lookups without disabling database foreign keys."""
    segment = store == "segment"
    fact = CanonicalMemberFact(
        id=uuid4(), issuer_cik=CPB if segment else QSR,
        accession_number=SEGMENT_ACCN if segment else ACCN,
        canonical_concept="segment_revenue" if segment else "brand_intangible_carrying_value",
        member_key="meals_beverages" if segment else "trade_names",
        member_as_filed="cpb:MealsBeveragesMember" if segment else "us-gaap:TradeNamesMember",
        axis_as_filed=SEGMENT_AXIS if segment else CLASS_AXIS,
        dimensions=SEGMENT_CONTEXT if segment else QSR_CONTEXT,
        context_key={SEGMENT_AXIS: "meals_beverages"} if segment else {
            **QSR_CONTEXT, CLASS_AXIS: "trade_names",
        }, fiscal_year=2025, period_end=SEGMENT_END if segment else END,
        value=SEGMENT_VALUE if segment else VALUE, unit="USD", selected_from_raw_fact_id=uuid4(),
        mapping_version=MAPPING_VERSION,
    )
    raw = SimpleNamespace(accession_number=fact.accession_number, period_end=fact.period_end,
                          value=fact.value, unit="USD", dimensions=fact.dimensions,
                          taxonomy="us-gaap", concept="Revenues" if segment else CONCEPT)
    filing = SimpleNamespace(issuer_cik=fact.issuer_cik)
    # A raw miss also misses the filing, which is outer-joined THROUGH the raw fact.
    result = None if missing == "member" else (
        fact, None if missing == "raw" else raw, None if missing in {"raw", "filing"} else filing,
    )

    class MissingLookup:
        async def execute(self, statement):
            return SimpleNamespace(one_or_none=lambda: result)

    row = _segment(fact) if segment else _brand(fact)
    assert row.source_member_fact_id is not None
    builder = segment_payload_citation if segment else brand_figure_citation
    await _assert_unresolvable(MissingLookup(), row, builder)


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
