"""`make rescore`: re-score every stored issuer from the facts the database holds.

No EDGAR, Tiingo or Bank of Canada fetch: it calls `pipeline.run.score_issuer`, the same
loop the nightly pipeline runs after ingesting, so it picks the same years and models.
The post-deploy step whenever a scorer starts storing something new (Ops 13: each
component's input and contribution). Append-only like every scoring run (AD-6): each
new run supersedes the prior one, exactly as the nightly cron does.

    make rescore                         # every issuer
    make rescore ARGS="0000320193 ..."   # only these CIKs

Exits 1 if it scored nothing, so an empty store or a mistyped CIK cannot pass for a
successful run (project-context, 2026-12-01).
"""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import Issuer
from pipeline.run import score_issuer


async def rescore(ciks: list[str]) -> int:
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    total = 0
    async with sessionmaker() as session:
        issuers = (await session.execute(select(Issuer).order_by(Issuer.ticker))).scalars().all()
        for issuer in issuers:
            if ciks and issuer.cik not in ciks:
                continue
            _, scored = await score_issuer(session, issuer.cik)
            await session.commit()
            runs = sum(len(v) for v in scored.values())
            total += runs
            print(f"{issuer.ticker:6} {runs:4} runs  " + "  ".join(f"{m}={len(y)}" for m, y in scored.items()))
    print(f"rescored {total} runs")
    return total


def main(argv: list[str]) -> int:
    return 0 if asyncio.run(rescore(argv)) > 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
