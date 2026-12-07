"""List the candidates behind every open ambiguous_selection warning. Read-only.

    make py F=scripts/ambiguity_candidates.py                 # every issuer
    make py F=scripts/ambiguity_candidates.py ARGS=AAPL       # one or more tickers

For each open (concept, fiscal year) warning, prints every raw fact that competes for
it after canonicalization's own filters, with the filing it came from: form type,
filing date, the year that filing reports (Ops 32's derived period) and whether the
candidate is "as originally filed". Used to predict what a selection rule will pick
before the rule is written (Ops 33 T2), and to check the result afterwards.
"""

from __future__ import annotations

import asyncio
import sys
from collections import defaultdict

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import DataQualityIssue, Filing, IssueStatus, Issuer, RawFact
from canonicalization.canonicalize import (
    _filing_period_years,
    _is_full_year_duration,
    _issuer_fye_day,
    _matches_fiscal_year_end,
)
from canonicalization.mappings import SOURCE_PRIORITY, SOURCE_TO_CANONICAL


async def main(tickers: list[str]) -> None:
    async with get_sessionmaker()() as session:
        query = select(Issuer).order_by(Issuer.ticker)
        if tickers:
            query = query.where(Issuer.ticker.in_(tickers))
        for issuer in (await session.execute(query)).scalars():
            filings = {
                f.accession_number: f
                for f in (
                    await session.execute(select(Filing).where(Filing.issuer_cik == issuer.cik))
                ).scalars()
            }
            if not filings:
                continue
            issues = (
                await session.execute(
                    select(DataQualityIssue).where(
                        DataQualityIssue.accession_number.in_(list(filings)),
                        DataQualityIssue.issue_type == "ambiguous_selection",
                        DataQualityIssue.status == IssueStatus.needs_review,
                    )
                )
            ).scalars().all()
            wanted = {
                (i.detail["canonical_concept"], i.detail["fiscal_year"]) for i in issues if i.detail
            }
            if not wanted:
                continue
            raw = (
                await session.execute(
                    select(RawFact).where(RawFact.accession_number.in_(list(filings)))
                )
            ).scalars().all()
            years = _filing_period_years(filings, raw)
            fye_day = _issuer_fye_day(filings)
            grouped = defaultdict(list)
            for rf in raw:
                if rf.dimensions or rf.period_end is None:
                    continue
                canonical = SOURCE_TO_CANONICAL.get((rf.taxonomy, rf.concept))
                if canonical is None:
                    continue
                if not _is_full_year_duration(rf) or not _matches_fiscal_year_end(rf, fye_day):
                    continue
                key = (canonical, rf.period_end.year)
                if key in wanted:
                    grouped[key].append(rf)
            print(f"\n=== {issuer.ticker} ({issuer.cik}) — {len(wanted)} open")
            for key in sorted(wanted):
                print(f"  {key[0]} FY{key[1]}")
                rows = sorted(
                    grouped[key],
                    key=lambda rf: (filings[rf.accession_number].filing_date, rf.accession_number),
                )
                for rf in rows:
                    f = filings[rf.accession_number]
                    orig = "ORIG" if years[rf.accession_number] == key[1] else "comp"
                    prio = SOURCE_PRIORITY.get((rf.taxonomy, rf.concept), 0)
                    print(
                        f"    {f.filing_date} {f.form_type:<7} {rf.accession_number} "
                        f"reports {years[rf.accession_number]} {orig} p{prio} "
                        f"{rf.concept} = {rf.value}"
                    )


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
