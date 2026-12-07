"""Consistent company reads and their canonical-history cache generation.

Each endpoint gets one database snapshot. The generation lets the page detect when
independently cached endpoint responses were read before and after a canonical change.
It is not a run id: historical rows also matter to the citation restatement guard.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_session
from canonicalization.mappings.engine import MAPPING_VERSION


async def get_snapshot_session(session: AsyncSession = Depends(get_session)) -> AsyncIterator[AsyncSession]:
    # Must be the transaction's first statement. In READ COMMITTED, a pipeline commit
    # between the history guard and current-fact queries could make restated=False
    # accompany a newly changed value. A read-only repeatable snapshot prevents that.
    await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    yield session


async def canonical_generation(session: AsyncSession, cik: str) -> str:
    """Fingerprint every canonical row, including superseded and older mappings.

    Canonical rows are append-only (AD-2); replacement appends a new UUID and retires
    the old one. Including the retirement flag also detects a removed current fact
    without a replacement. Filed tags and filing metadata can be refreshed separately,
    so they also participate. Sorting makes the digest stable across query plans.
    """
    result = await session.execute(
        text("""
            SELECT md5(:version || ':' || :cik || ':' || COALESCE(
                string_agg(jsonb_build_array(
                    cf.id, cf.superseded, cf.accession_number, cf.canonical_concept,
                    cf.fiscal_year, cf.period_end, cf.mapping_version, cf.value,
                    cf.unit, cf.derivation, cf.selected_from_raw_fact_id,
                    rf.taxonomy, rf.concept,
                    f.form_type, f.filing_date, f.fiscal_year, f.fiscal_year_end,
                    f.primary_document, f.is_inline_xbrl
                )::text, ',' ORDER BY cf.id), ''
            ))
            FROM canonical_facts cf
            LEFT JOIN raw_facts rf ON rf.id = cf.selected_from_raw_fact_id
            JOIN filings f ON f.accession_number = cf.accession_number
            WHERE cf.issuer_cik = :cik
        """),
        {"version": MAPPING_VERSION, "cik": cik},
    )
    return result.scalar_one()
