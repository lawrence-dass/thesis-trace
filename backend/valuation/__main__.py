"""`make reverse-dcf`: materialize every stored issuer's reverse DCF under the current spec.

Reads only what the database already holds (canonical facts and stored prices), with no
EDGAR fetch. That makes it safe on the dev store, and it is the post-deploy step for a
spec bump: `load_reverse_dcf` serves only the CURRENT spec version, so after
reverse_dcf_v2 ships every company page shows no reverse DCF until this runs or the
06:00 cron does (AD-1's standing consequence). Idempotent: the write is an upsert.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import Issuer
from valuation.reverse_dcf import SPEC_VERSION
from valuation.store import materialize_reverse_dcf


async def main() -> None:
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    async with sessionmaker() as session:
        issuers = (await session.execute(select(Issuer).order_by(Issuer.ticker))).scalars().all()
        for issuer in issuers:
            year = await materialize_reverse_dcf(
                session, issuer.cik, is_capital_intensive=issuer.is_capital_intensive
            )
            print(f"{issuer.ticker}: {SPEC_VERSION} FY{year}" if year else f"{issuer.ticker}: no facts")
        await session.commit()


if __name__ == "__main__":
    asyncio.run(main())
