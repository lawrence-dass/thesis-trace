"""Each filing's main document, from EDGAR's submissions JSON (Ops 18a).

`data.sec.gov/submissions/CIK##########.json` is COLUMNAR: `filings.recent` holds
parallel arrays (`accessionNumber`, `primaryDocument`, `isInlineXBRL`, ...) indexed
together. The newest ~1,000 filings of any form are there; older ones are in the pages
named by `filings.files`, each with the same columnar arrays at its TOP level.

Pure: no network, no database. `ingestion.edgar.fetch_submissions` fetches the pages.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FilingDocument:
    primary_document: str | None  # as EDGAR gives it; None when EDGAR leaves it blank
    is_inline_xbrl: bool | None   # EDGAR's 1/0 flag; None when absent


def _columns(page: dict) -> dict:
    """The columnar block of one page: `filings.recent` on the main JSON, the page
    itself on an older-filings page."""
    recent = (page.get("filings") or {}).get("recent")
    return recent if recent is not None else page


def parse_filing_document(document, inline) -> FilingDocument:
    """Shared normalization for submissions and their saved snapshot."""
    return FilingDocument(
        primary_document=(document.strip() or None) if isinstance(document, str) else None,
        is_inline_xbrl=_flag(inline),
    )


def _flag(raw) -> bool | None:
    if raw in (1, "1", True):
        return True
    if raw in (0, "0", False):
        return False
    return None


def parse_submissions(pages: list[dict]) -> dict[str, FilingDocument]:
    """accession number -> its main document, across every page."""
    out: dict[str, FilingDocument] = {}
    for page in pages:
        cols = _columns(page)
        accessions = cols.get("accessionNumber") or []
        documents = cols.get("primaryDocument") or []
        inline = cols.get("isInlineXBRL") or []
        for i, accession in enumerate(accessions):
            document = documents[i] if i < len(documents) else None
            out[accession] = parse_filing_document(document, inline[i] if i < len(inline) else None)
    return out
