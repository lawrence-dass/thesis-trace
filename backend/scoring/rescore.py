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
from app.models import Issuer, Model, ScoreRun
from pipeline.run import score_issuer
from scoring.runner import _accession_for, score_piotroski


async def _restore_stale_piotroski(session, issuer_cik: str, scored_years: list[int]) -> list[int]:
    """Re-score current Piotroski runs the loop above did not reach (Ops 37).

    `score_issuer` scores only years with a prior year present. A run stored for a
    year that has since stopped qualifying stays current and keeps being served:
    seven first years (BCE FY2015, CCJ FY2015, CP FY2007, OTEX FY2006, QSR FY2011,
    SHOP FY2014, SU FY2015) still carried a 2026-08-21 piotroski_v1 "0, Weak" with
    all nine signals unavailable. Bringing such a run onto the current spec makes
    it say what is known (here, nothing) instead of an outdated rule's verdict.
    """
    # Only v1 used the lower-bound policy this repair replaces. A different
    # version may belong to a newer deployment sharing the same database.
    stale = (
        await session.execute(
            select(ScoreRun.fiscal_year).where(
                ScoreRun.issuer_cik == issuer_cik,
                ScoreRun.model == Model.piotroski,
                ScoreRun.superseded.is_(False),
                ScoreRun.formula_version == "piotroski_v1",
            )
        )
    ).scalars().all()
    years = []
    for year in sorted(y for y in stale if y not in scored_years):
        # A run must cite the filing behind its year's facts. With none left, it
        # cannot be re-scored here: name it for the operator rather than abort the
        # whole rescore (the post-deploy check then finds it still on the old spec).
        if not await _accession_for(session, issuer_cik, year):
            print(f"  cannot re-score stale piotroski FY{year} for {issuer_cik}: no canonical fact for that year")
            continue
        await score_piotroski(session, issuer_cik, year)
        years.append(year)
    return years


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
            stale = await _restore_stale_piotroski(session, issuer.cik, scored["piotroski"])
            await session.commit()
            runs = sum(len(v) for v in scored.values()) + len(stale)
            total += runs
            print(f"{issuer.ticker:6} {runs:4} runs  " + "  ".join(f"{m}={len(y)}" for m, y in scored.items())
                  + (f"  stale piotroski re-scored: {stale}" if stale else ""))
    print(f"rescored {total} runs")
    return total


def main(argv: list[str]) -> int:
    return 0 if asyncio.run(rescore(argv)) > 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
