"""Does a filer's tagged operating cash flow equal its statement's final operating line?

Ops 43 (#248). IFRS defines `CashFlowsFromUsedInOperations` as cash from operations
BEFORE interest and taxes paid; `ifrs-full_v4` therefore flagged it as not like-for-like.
Suncor uses that tag for its FINAL "cash flow provided by operating activities" line.
This script reads the filed cash-flow statement and prints the line next to the stored
figure, so the claim rests on the filing, not on the tag's definition. Read-only: it
fetches from www.sec.gov through the project's throttled client and writes nothing to
the database.

    make py F=scripts/verify_operating_cash_flow_line.py ARGS="<cik> <accession> [...] --save DIR"

Each accession is checked against the stored canonical `cash_from_operations` of the
same filing. Prints, per filing: the document read, every statement line matching the
final-operating-line phrases with the numbers on it, and the stored value in millions.
"""
import argparse
import asyncio
import html
import re
from pathlib import Path

from sqlalchemy import select

from app.db import get_sessionmaker
from app.models import CanonicalFact, Filing
from canonicalization.mappings import MAPPING_VERSION
from ingestion.edgar import _fetch_json, _fetch_text

ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
STATEMENT = re.compile(r"statements? of cash flows?", re.I)
FINAL_LINE = re.compile(r"cash (?:flows? )?(?:provided by|from|generated from) operating activities", re.I)
# Thousands separated by commas OR spaces: Suncor prints "8 966", not "8,966".
NUMBER = re.compile(r"\(?\d{1,3}(?:[ ,]\d{3})+\)?|\(?\d{3,6}\)?")


def plain(doc: str) -> str:
    text = re.sub(r"<[^>]+>", " ", doc)
    text = html.unescape(text).replace("\xa0", " ").replace("​", " ")  # zero-width spaces in inline XBRL
    return re.sub(r"\s+", " ", text)


async def stored_millions(cik: str, accession: str) -> tuple[int, float | None]:
    async with get_sessionmaker()() as session:
        filing = await session.get(Filing, accession)
        value = (await session.execute(select(CanonicalFact.value).where(
            CanonicalFact.issuer_cik == cik.zfill(10),
            CanonicalFact.canonical_concept == "cash_from_operations",
            CanonicalFact.fiscal_year == filing.fiscal_year,
            CanonicalFact.mapping_version == MAPPING_VERSION,
            CanonicalFact.superseded.is_(False),
        ))).scalar_one_or_none()
        return filing.fiscal_year, (float(value) / 1e6 if value is not None else None)


async def check(cik: str, accession: str, save: Path | None) -> None:
    acc = accession.replace("-", "")
    base = ARCHIVE.format(cik=int(cik), acc=acc)
    fiscal_year, stored = await stored_millions(cik, accession)
    print(f"\n== {accession} FY{fiscal_year}: stored cash_from_operations {stored:,.0f}M")
    items = (await _fetch_json(base + "index.json"))["directory"]["item"]
    names = [i["name"] for i in items if i["name"].lower().endswith((".htm", ".html"))]
    # Exhibits first (Suncor files its statements as an exhibit to the 40-F).
    names.sort(key=lambda n: (("ex99" not in n.lower() and "ex-99" not in n.lower()), n))
    for name in names:
        doc = await _fetch_text(base + name)
        text = plain(doc)
        heading = STATEMENT.search(text)
        if not heading:
            continue
        if save:
            (save / f"{acc}-{name}").write_text(doc)
        statement = text[heading.start():]
        hits = [(m.start(), statement[m.start(): m.start() + 160]) for m in FINAL_LINE.finditer(statement)][:4]
        if not hits:
            continue
        print(f"document: {base}{name}")
        for _, snippet in hits:
            print(f"  ...{snippet}...")
            print(f"     numbers: {NUMBER.findall(snippet)[:4]}")
        return
    print("  no statement of cash flows with an operating-activities line found")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cik")
    parser.add_argument("accessions", nargs="+")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    for accession in args.accessions:
        await check(args.cik, accession, args.save)


asyncio.run(main())
