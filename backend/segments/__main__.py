"""`make segments`: materialize segment payloads and kinds for every stored issuer.

Reads only what the database already holds — no EDGAR fetch — so it is safe to
run against the dev store and right after a deploy. Idempotent.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import Issuer
from segments.kinds import materialize_segment_kind
from segments.store import materialize_segment_payloads


async def main() -> None:
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        raise RuntimeError("DATABASE_URL is not configured.")
    async with sessionmaker() as session:
        issuers = (await session.execute(select(Issuer).order_by(Issuer.ticker))).scalars().all()
        for issuer in issuers:
            summary = await materialize_segment_payloads(session, issuer.cik)
            if any(summary.values()):
                print(f"{issuer.ticker} segment payloads: {summary}")
            print(f"{issuer.ticker} segment kind: {await materialize_segment_kind(session, issuer.cik)}")
        await session.commit()


if __name__ == "__main__":
    asyncio.run(main())
