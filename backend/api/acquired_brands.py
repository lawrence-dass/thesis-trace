"""The Acquired Brands section's payload (Story 13.7b).

Reads what Epic 13 already stores and computes nothing new: `brand_figures` at the
CURRENT mapping version and the three CURRENT formula versions only (an older
version's rows coexist by design, AD-2, and must never mix in: 13.6c's F2). Each value
goes through `member_figure_out`, so a value that cannot be cited reaches the page as
an explained absence, never as a number (AD-19).

A filer with no brand figures gets the reason `brand_coverage_v1` declares for it,
never one inferred from the missing rows (D-ab).
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.member_provenance import member_figure_out
from api.schemas import AcquiredBrandsOut, BrandSeriesOut, BrandYearOut
from app.models import BrandFigure, IssuerSegmentKind
from brands import impairment as impairment_stage
from brands import store as brand_store
from brands.coverage import BRAND_COVERAGE
from canonicalization.mappings import MAPPING_VERSION, MEMBER_LABELS
from segments.kinds import SEGMENT_KINDS

CARRYING = brand_store.FORMULA_VERSION
IMPAIRMENT = impairment_stage.FORMULA_VERSION
DISCLOSURE = brand_store.DISCLOSURE_FORMULA_VERSION
CURRENT_VERSIONS = (CARRYING, IMPAIRMENT, DISCLOSURE)


async def _segment_kind(session: AsyncSession, issuer_cik: str) -> str | None:
    return (await session.execute(
        select(IssuerSegmentKind.kind).where(
            IssuerSegmentKind.issuer_cik == issuer_cik,
            IssuerSegmentKind.kind_version == SEGMENT_KINDS.kind_version,
        )
    )).scalar_one_or_none()


async def _series(session: AsyncSession, issuer_cik: str, key: str, rows: list[BrandFigure]) -> BrandSeriesOut:
    by_year: dict[int, dict[str, BrandFigure]] = defaultdict(dict)
    for row in rows:
        by_year[row.fiscal_year][row.formula_version] = row
    years = []
    for fiscal_year in sorted(by_year):
        found = by_year[fiscal_year]
        carrying = found.get(CARRYING) or found.get(DISCLOSURE)
        impairment = found.get(IMPAIRMENT)
        period_end = next((r.period_end for r in (carrying, impairment) if r and r.period_end), None)
        years.append(BrandYearOut(
            fiscal_year=fiscal_year,
            period_end=period_end.isoformat() if period_end else None,
            carrying=await member_figure_out(session, carrying) if carrying else None,
            basis=carrying.basis if carrying else None,
            caveats=list(carrying.caveats or []) if carrying else [],
            impairment=await member_figure_out(session, impairment) if impairment else None,
        ))
    levels = {r.level for r in rows if r.formula_version == IMPAIRMENT and r.level}
    return BrandSeriesOut(
        key=key,
        # The spec's words. A stored key with no label is a mapping defect: raise, never
        # invent a label from the key.
        label=MEMBER_LABELS[(issuer_cik, key)],
        kind=rows[0].kind,
        impairment_level=levels.pop() if len(levels) == 1 else None,
        years=years,
    )


async def acquired_brands_for_issuer(session: AsyncSession, issuer_cik: str) -> AcquiredBrandsOut:
    segment_kind = await _segment_kind(session, issuer_cik)
    rows = (await session.execute(
        select(BrandFigure).where(
            BrandFigure.issuer_cik == issuer_cik,
            BrandFigure.mapping_version == MAPPING_VERSION,
            BrandFigure.formula_version.in_(CURRENT_VERSIONS),
        )
    )).scalars().all()
    if not rows:
        absence = BRAND_COVERAGE.absence_for(issuer_cik)
        return AcquiredBrandsOut(
            status="insufficient_data",
            reason_code=absence.reason_code,
            reason_note=absence.note,
            segment_kind=segment_kind,
        )

    by_key: dict[str, list[BrandFigure]] = defaultdict(list)
    for row in rows:
        by_key[row.brand_key].append(row)
    series = [await _series(session, issuer_cik, key, by_key[key]) for key in sorted(by_key)]
    named = [s for s in series if s.kind == "named_brand"]
    aggregates = [s for s in series if s.kind == "aggregate"]

    def one(kind: str) -> BrandSeriesOut | None:
        found = [s for s in series if s.kind == kind]
        if len(found) > 1:
            raise ValueError(f"{issuer_cik}: {len(found)} {kind} series, expected at most one")
        return found[0] if found else None

    # A filer that names no brand (ZTS) shows its aggregate as the one row it has. Where
    # brands are named, the aggregate is the filer's own total and never a bar.
    if named:
        brands, filer_total = named, one("aggregate")
    else:
        brands, filer_total = aggregates, None

    latest = max(
        (r.fiscal_year for r in rows if r.formula_version != DISCLOSURE),
        default=max(r.fiscal_year for r in rows),
    )
    latest_period_end = next(
        (r.period_end for r in rows if r.fiscal_year == latest and r.period_end), None
    )
    return AcquiredBrandsOut(
        status="ok",
        segment_kind=segment_kind,
        latest_fiscal_year=latest,
        latest_period_end=latest_period_end.isoformat() if latest_period_end else None,
        brands=brands,
        filer_total=filer_total,
        residual=one("residual"),
        disclosure=one("disclosure"),
    )
