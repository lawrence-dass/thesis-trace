"""Cite a per-brand or per-segment figure down to its filed fact (Story 13.7a, AD-19).

The chain is row -> canonical_member_facts -> raw_facts. Every link must exist AND agree
with the row, or there is no citation. And with no citation there is no value
(`member_figure_out`, enforced by `MemberFigureOut`'s validator). On the dev store
(2026-12-03) all 143 stored values pass every check below, so none is withheld today; the
checks exist so a broken chain can never be shown as fact.

The member cited is the one on the row's own axis, read from the fact's verbatim
dimensions. For QSR that is the brand (qsr:TimHortonsMember), while the fact's
`member_as_filed` is the trade-names class member (golden_harness finding, Story 13.6b).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas import MemberCitation, MemberFigureOut, Provenance
from app.models import BrandFigure, CanonicalMemberFact, Filing, RawFact, SegmentPayload
from canonicalization.mappings import resolve_brand_identity
from formulas.engine import load_spec

UNRESOLVABLE = "provenance_unresolvable"


def _identity_agrees(row, fact: CanonicalMemberFact, dimensions: dict, axis: str) -> bool:
    if dimensions.get(fact.axis_as_filed) != fact.member_as_filed:
        return False
    if isinstance(row, SegmentPayload):
        return (row.member_key, row.canonical_concept, axis) == (
            fact.member_key, fact.canonical_concept, fact.axis_as_filed,
        )
    # Only the mapped axis is normalized; qualifiers and QSR's brand axis stay
    # verbatim. Do not resolve identity from a context that contradicts the raw one.
    normalized = {**dimensions, fact.axis_as_filed: fact.member_key}
    if fact.context_key != normalized:
        return False
    identity = resolve_brand_identity(fact.issuer_cik, fact.member_key, fact.context_key)
    if not identity or (identity.brand_key, identity.source_axis) != (row.brand_key, axis):
        return False
    try:
        spec = load_spec(row.formula_version)
    except FileNotFoundError:
        return False
    # Read the stamped formula's declarations, never today's default or a new figure.
    return row.figure == spec.raw.get("figure") and fact.canonical_concept in spec.raw.get("inputs", [])


async def _chain(session: AsyncSession, row, axis: str) -> Provenance | None:
    if row.source_member_fact_id is None:
        return None
    source = (await session.execute(
        select(CanonicalMemberFact, RawFact, Filing)
        .outerjoin(RawFact, RawFact.id == CanonicalMemberFact.selected_from_raw_fact_id)
        .outerjoin(Filing, Filing.accession_number == RawFact.accession_number)
        .where(CanonicalMemberFact.id == row.source_member_fact_id)
    )).one_or_none()
    if source is None:
        return None
    fact, raw, filing = source
    if raw is None or filing is None:
        return None
    dimensions = fact.dimensions or {}
    agrees = (
        fact.issuer_cik == row.issuer_cik
        and filing.issuer_cik == row.issuer_cik
        and fact.fiscal_year == row.fiscal_year
        and fact.period_end == row.period_end
        and fact.value == row.value
        and fact.unit == row.unit
        and axis in dimensions
        and raw.accession_number == fact.accession_number
        and raw.period_end == fact.period_end
        and raw.value == fact.value
        and raw.unit == fact.unit
        and raw.dimensions == dimensions
        and _identity_agrees(row, fact, dimensions, axis)
    )
    if not agrees:
        return None
    if isinstance(row, SegmentPayload):
        if (row.accession_number, row.member_as_filed) != (fact.accession_number, fact.member_as_filed):
            return None
    return Provenance(
        accession_number=fact.accession_number,
        canonical_concept=fact.canonical_concept,
        fiscal_year=row.fiscal_year,
        period_end=fact.period_end.isoformat(),
        derivation=None,
        member=MemberCitation(
            xbrl_concept=f"{raw.taxonomy}:{raw.concept}",
            axis=axis,
            member=dimensions[axis],
            dimensions=dimensions,
        ),
    )


async def brand_figure_citation(session: AsyncSession, row: BrandFigure) -> Provenance | None:
    return await _chain(session, row, row.source_axis)


async def segment_payload_citation(session: AsyncSession, row: SegmentPayload) -> Provenance | None:
    return await _chain(session, row, row.axis)


async def member_figure_out(session: AsyncSession, row: BrandFigure | SegmentPayload) -> MemberFigureOut:
    """A stored row as the API may show it: a cited value, or no value and why."""
    if row.value is None:
        return MemberFigureOut(value=None, reason=row.reason or UNRESOLVABLE)
    cite = brand_figure_citation if isinstance(row, BrandFigure) else segment_payload_citation
    provenance = await cite(session, row)
    if provenance is None:
        return MemberFigureOut(value=None, reason=UNRESOLVABLE)
    return MemberFigureOut(value=float(row.value), unit=row.unit, provenance=provenance)
