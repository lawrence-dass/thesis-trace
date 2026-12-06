"""Each stored filing's main document, backfilled from EDGAR submissions (Ops 18a).

Dry run by default: prints what would change. `--apply` writes.

Two sources, so production never re-fetches and receives exactly what dev verified:
  --fetch           live data.sec.gov submissions for every stored issuer (dev), and
                    rewrite the committed snapshot with the stored accessions' documents
  (default)         read the committed snapshot (production, re-runs)

Writes only filings.primary_document / is_inline_xbrl, through
raw_store.repository.apply_filing_documents (never creates a filing, never touches
another issuer, never replaces a known value with None).

    make filing-documents ARGS=--fetch          # dev: fetch + snapshot, dry run
    make filing-documents APPLY=1               # dev: write from the snapshot
    make prod-filing-documents [YES=1]          # production, from the snapshot
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from types import SimpleNamespace
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "backend" / "ingestion" / "snapshots" / "filing_documents.json"
ANNUAL_FORMS = ("10-K", "10-K/A", "40-F", "40-F/A")


def load_snapshot(path: Path = SNAPSHOT) -> dict[str, dict[str, object]]:
    from ingestion.submissions import parse_filing_document

    raw = json.loads(path.read_text())
    return {
        cik: {accn: parse_filing_document(d["primary_document"], d["is_inline_xbrl"]) for accn, d in docs.items()}
        for cik, docs in raw["issuers"].items()
    }


def write_snapshot(documents: dict[str, dict], fetched: str, path: Path = SNAPSHOT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "source": "data.sec.gov/submissions (primaryDocument, isInlineXBRL)",
        "fetched": fetched,
        "issuers": {
            cik: {accn: {"primary_document": d.primary_document, "is_inline_xbrl": d.is_inline_xbrl}
                  for accn, d in sorted(docs.items())}
            for cik, docs in sorted(documents.items())
        },
    }
    path.write_text(json.dumps(body, indent=1, sort_keys=False) + "\n")


async def coverage(session, documents=None) -> int:
    """Per ticker: annual filings stored, with a document, inline true/false/unknown.
    Every annual filing still without a document is named. Returns that count."""
    from app.models import Filing, Issuer

    rows = (await session.execute(
        select(Issuer.cik, Issuer.ticker, Filing.accession_number, Filing.form_type, Filing.fiscal_year,
               Filing.primary_document, Filing.is_inline_xbrl)
        .join(Issuer, Issuer.cik == Filing.issuer_cik)
        .where(Filing.form_type.in_(ANNUAL_FORMS))
        .order_by(Issuer.ticker, Filing.fiscal_year)
    )).all()
    missing = 0
    by_ticker: dict[str, list] = {}
    for r in rows:
        doc = documents.get(r.cik, {}).get(r.accession_number) if documents is not None else None
        projected = SimpleNamespace(**dict(r._mapping))
        if doc is not None:
            if doc.primary_document is not None:
                projected.primary_document = doc.primary_document
            if doc.is_inline_xbrl is not None:
                projected.is_inline_xbrl = doc.is_inline_xbrl
        by_ticker.setdefault(r.ticker, []).append(projected)
    for ticker, filings in by_ticker.items():
        inline = Counter("true" if f.is_inline_xbrl else "false" if f.is_inline_xbrl is False else "unknown"
                         for f in filings)
        with_doc = sum(f.primary_document is not None for f in filings)
        print(f"{ticker:5} annual={len(filings):3} document={with_doc:3} "
              f"inline true={inline['true']} false={inline['false']} unknown={inline['unknown']}")
        for form in sorted({f.form_type for f in filings}):
            group = [f for f in filings if f.form_type == form]
            flags = Counter("true" if f.is_inline_xbrl else "false" if f.is_inline_xbrl is False else "unknown"
                            for f in group)
            print(f"      form={form} annual={len(group)} document={sum(f.primary_document is not None for f in group)} "
                  f"inline true={flags['true']} false={flags['false']} unknown={flags['unknown']}")
        for f in filings:
            if f.primary_document is None:
                missing += 1
                print(f"      MISSING {f.accession_number} {f.form_type} FY{f.fiscal_year}")
    print(f"{len(rows)} annual filings, {missing} without a main document")
    return missing


async def _run(argv: list[str]) -> int:
    from datetime import date

    from app.db import get_sessionmaker
    from app.models import Filing, Issuer
    from raw_store.repository import apply_filing_documents

    do_apply = "--apply" in argv
    async with get_sessionmaker()() as session:
        issuers = (await session.execute(select(Issuer.cik, Issuer.ticker).order_by(Issuer.ticker))).all()
        if not issuers or not (await session.execute(select(Filing.accession_number).where(
            Filing.form_type.in_(ANNUAL_FORMS)
        ).limit(1))).first():
            print("FAIL filing documents: no stored annual filings; the check proves nothing")
            return 1
        if "--fetch" in argv:
            from ingestion.edgar import fetch_submissions
            from ingestion.submissions import parse_submissions

            stored = set((await session.execute(select(Filing.accession_number))).scalars())
            documents = {}
            for cik, ticker in issuers:
                print(f"fetch {ticker} CIK{cik}")
                parsed = parse_submissions(await fetch_submissions(cik))
                # Only accessions ThesisTrace stores: the snapshot is evidence, not a mirror.
                documents[cik] = {a: d for a, d in parsed.items() if a in stored}
            write_snapshot(documents, date.today().isoformat())
            print(f"snapshot written: {SNAPSHOT.relative_to(ROOT)}")
        else:
            documents = load_snapshot()

        totals = Counter()
        for cik, ticker in issuers:
            counts = await apply_filing_documents(session, cik, documents.get(cik, {}), dry_run=not do_apply)
            totals.update(counts)
            print(f"{ticker:5} {'updated' if do_apply else 'would update'}={counts['updated']} "
                  f"unchanged={counts['unchanged']} not_in_submissions={counts['not_in_submissions']}")
        await coverage(session, documents)
        if do_apply:
            await session.commit()
            print(f"{totals['updated']} filings updated")
        else:
            await session.rollback()
            print(f"{totals['updated']} would change (dry run; APPLY=1 to write)")
    return 0


async def run(argv: list[str]) -> int:
    try:
        return await _run(argv)
    except Exception as error:
        # Connection errors can contain credentials; keep the named verdict safe.
        print(f"FAIL filing documents: {type(error).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(sys.argv[1:])))
