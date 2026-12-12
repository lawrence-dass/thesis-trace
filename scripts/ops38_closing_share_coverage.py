"""Ops 38 (#242): which year-end share counts exist, per filer and fiscal year.

Read-only against the dev store. For every fiscal year whose shares_outstanding is
selected today, reports the weighted-average value in use and each closing-count
candidate filed AT that year end, so the story can decide coverage before changing
any mapping. Run: make py F=scripts/ops38_closing_share_coverage.py [ARGS=TICKER...]
"""

import asyncio
import os
import sys

import asyncpg

TICKERS = sys.argv[1:] or ["KO", "CPB", "SHOP", "BCE", "NKE", "AAPL", "CP", "NVDA", "OTEX", "QSR", "ZTS"]

WEIGHTED = ("WeightedAverageNumberOfSharesOutstandingBasic", "WeightedAverageShares")

QUERY = """
with sel as (
  select i.ticker, i.cik, cf.fiscal_year, cf.period_end, cf.value as in_use, rf.concept as in_use_tag
  from canonical_facts cf
  join issuers i on i.cik = cf.issuer_cik
  join raw_facts rf on rf.id = cf.selected_from_raw_fact_id
  where cf.canonical_concept = 'shares_outstanding' and not cf.superseded
    and i.ticker = any($1::text[])
    -- Numeric order: max() on the text compares 'concepts_v9' above 'concepts_v22'.
    and cf.mapping_version = (select c2.mapping_version from canonical_facts c2
                              where c2.issuer_cik = cf.issuer_cik
                                and c2.canonical_concept = 'shares_outstanding'
                                and not c2.superseded
                              order by (regexp_replace(c2.mapping_version, '\\D', '', 'g'))::int desc
                              limit 1)
    and rf.concept = any($2::text[])
),
cand as (
  select f.issuer_cik as cik, rf.period_end, rf.concept,
         coalesce(rf.dimensions::text, 'null') as dims, max(rf.value) as value
  from raw_facts rf join filings f on f.accession_number = rf.accession_number
  where rf.concept in ('CommonStockSharesOutstanding', 'CommonStockSharesIssued',
                       'TreasuryStockShares', 'TreasuryStockCommonShares',
                       'NumberOfSharesOutstanding', 'NumberOfSharesIssued')
  group by 1, 2, 3, 4
)
select sel.ticker, sel.fiscal_year, sel.period_end, sel.in_use, sel.in_use_tag,
       c.concept, c.dims, c.value
from sel left join cand c on c.cik = sel.cik and c.period_end = sel.period_end
order by sel.ticker, sel.fiscal_year, c.concept, c.dims
"""


async def main() -> None:
    url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(url)
    try:
        rows = await conn.fetch(QUERY, TICKERS, list(WEIGHTED))
    finally:
        await conn.close()
    last = None
    for r in rows:
        key = (r["ticker"], r["fiscal_year"])
        if key != last:
            print(f"\n{r['ticker']} FY{r['fiscal_year']} {r['period_end']} in use "
                  f"{r['in_use']:,.0f} ({r['in_use_tag']})")
            last = key
        if r["concept"]:
            print(f"    {r['concept']:<32} {r['value']:>18,.0f}  {r['dims']}")


asyncio.run(main())
