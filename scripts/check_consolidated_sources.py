"""Verify consolidated facts' actual sources, not their default-null API member.

Dev-only, forced read-only. Inspect all retained canonical versions for the three
brand filers, so derived operands and older scored facts are included too. A
derived fact has no direct raw link by design; all direct inputs in its issuer's
canonical store are checked. This is a source-dimension check, NOT numerical
golden verification of historical scores.

    make py F=scripts/check_consolidated_sources.py
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import get_settings
from app.models import CanonicalFact, Issuer, RawFact

FILERS = ("CPB", "QSR", "ZTS")


def check_sources(ticker: str, rows: list[tuple[CanonicalFact, RawFact | None]]) -> int:
    failed = direct = derived = 0
    for fact, raw in rows:
        label = f"{ticker} FY{fact.fiscal_year} {fact.canonical_concept}"
        if fact.selected_from_raw_fact_id is None and fact.derivation:
            derived += 1
        elif raw is None:
            print(f"FAIL {label}: missing direct raw source")
            failed += 1
        else:
            direct += 1
            if raw.dimensions:
                print(f"FAIL {label}: dimensioned raw source {raw.dimensions}")
                failed += 1
    if not direct:
        print(f"FAIL {ticker}: no direct canonical sources read; check proves nothing")
        return 1
    print(f"{'FAIL' if failed else 'PASS'} {ticker}: {direct} direct sources, {derived} declared derived facts, {failed} failures")
    return failed


async def main() -> int:
    engine = None
    try:
        url = make_url(get_settings().database_url or "")
        if url.host not in {"localhost", "127.0.0.1", "::1"}:
            print("FAIL sources: only the local dev store may be read")
            return 1
        engine = create_async_engine(url, connect_args={
            "server_settings": {"default_transaction_read_only": "on"},
        })
        failed = read = 0
        async with async_sessionmaker(engine)() as session:
            if (await session.execute(text("SHOW transaction_read_only"))).scalar_one() != "on":
                print("FAIL sources: transaction is not read-only")
                return 1
            for ticker in FILERS:
                rows = (await session.execute(
                    select(CanonicalFact, RawFact)
                    .join(Issuer, Issuer.cik == CanonicalFact.issuer_cik)
                    .outerjoin(RawFact, RawFact.id == CanonicalFact.selected_from_raw_fact_id)
                    .where(Issuer.ticker == ticker)
                )).all()
                failed += check_sources(ticker, rows)
                read += len(rows)
        if not read:
            print("FAIL sources: no canonical rows read")
            return 1
        print(f"{read} canonical rows read, {failed} failures; transaction_read_only=on")
        return int(bool(failed))
    except Exception as error:
        # Connection exception text can contain credentials. Print only its type.
        print(f"FAIL sources: {type(error).__name__}")
        return 1
    finally:
        if engine is not None:
            await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
