"""Ops 18b: the citation map's size and restated count per ticker, read-only.

    make py F=scripts/citation_map_size.py ARGS="KO OTEX"

Backs AC 6's payload measurement and the restated-key count in engineering-findings.
"""
import asyncio
import json
import sys

from api.citations import get_citation_map
from app.db import get_sessionmaker

DEFAULT = ["KO", "OTEX", "BCE", "MSFT", "CPB", "SHOP"]


async def main(tickers: list[str]) -> int:
    async with get_sessionmaker()() as session:
        for ticker in tickers:
            citations = await get_citation_map(session, ticker)
            if citations is None:
                print(f"{ticker:5} not covered")
                continue
            body = json.dumps({"state": "ok", **citations.model_dump()})
            restated = sum(f.restated for f in citations.facts)
            no_document = sum(f.primary_document is None for f in citations.filings.values())
            print(f"{ticker:5} facts={len(citations.facts)} filings={len(citations.filings)} restated={restated} "
                  f"no_document={no_document} bytes={len(body)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:] or DEFAULT)))
