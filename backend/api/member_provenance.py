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

from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas import MemberCitation, MemberFigureOut, Provenance
from app.models import BrandFigure, CanonicalMemberFact, RawFact, SegmentPayload

UNRESOLVABLE = "provenance_unresolvable"


async def _chain(session: AsyncSession, row, axis: str) -> Provenance | None:
    if row.source_member_fact_id is None:
        return None
    fact = await session.get(CanonicalMemberFact, row.source_member_fact_id)
    if fact is None or fact.selected_from_raw_fact_id is None:
        return None
    raw = await session.get(RawFact, fact.selected_from_raw_fact_id)
    if raw is None:
        return None
    dimensions = fact.dimensions or {}
    agrees = (
        fact.issuer_cik == row.issuer_cik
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
    )
    if not agrees:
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
    provenance = await _chain(session, row, row.axis)
    if provenance is None:
        return None
    # The row keeps its own copy of the citation (13.5b); it must not disagree. (The
    # identity map returns the fact `_chain` already loaded; no second query.)
    fact = await session.get(CanonicalMemberFact, row.source_member_fact_id)
    if (row.accession_number, row.member_as_filed) != (fact.accession_number, fact.member_as_filed):
        return None
    return provenance


async def member_figure_out(session: AsyncSession, row: BrandFigure | SegmentPayload) -> MemberFigureOut:
    """A stored row as the API may show it: a cited value, or no value and why."""
    if row.value is None:
        return MemberFigureOut(value=None, reason=row.reason or UNRESOLVABLE)
    cite = brand_figure_citation if isinstance(row, BrandFigure) else segment_payload_citation
    provenance = await cite(session, row)
    if provenance is None:
        return MemberFigureOut(value=None, reason=UNRESOLVABLE)
    return MemberFigureOut(value=float(row.value), unit=row.unit, provenance=provenance)
