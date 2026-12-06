"""Story 13.8b: disposition every open data-quality row on Epic 13's eight filers.

Data-quality issues are write-only (`story_13_3_data_quality_issues_are_write_only`):
a fix stops a warning being raised but never retracts a stored one. This script is the
one-time, declarative close-out for the 34 rows on the pages Epic 13 built (D-ag). It
does not build an automatic retraction (D-ai).

Each row is matched by CONTENT, never by id, because production ids differ from dev's:
(ticker, issue_type, canonical_concept, fiscal_year, sorted values). The verdicts live in
`backend/data_quality/dispositions_v1.yaml`. The script does not trust them. It checks
each verdict against the data and refuses one that the evidence does not support (D-ah):

  resolved   the cause is fixed: the concept-year resolves at the CURRENT mapping
             version to the entry's `resolves_to` value.
  dismissed  not a real disagreement: the two values are one figure at two precisions
             (|fine - coarse| <= half the coarse value's unit) AND the concept-year
             resolves at the current mapping version. An ambiguous concept-year writes no
             canonical row (canonicalize.py, `continue` after flagging), so a warning
             whose year does not resolve is the only explanation of a missing figure on
             the page, and is never dismissed.
  accepted   everything else. Stays `needs_review` and visible (AD-17), with its cause in
             `detail.resolution`, which the page already renders (Ops 8).

    make dq-dispositions                  # dry run on dev: lists what would change
    make dq-dispositions APPLY=1          # write on dev
    make dq-dispositions ARGS=--evidence  # also prints AC 7's raw-source dimensions

Writes nothing, exit 1, on any surprise: an open row with no entry, an entry with no row
or with several, a verdict the evidence does not support, or a row whose status or
`resolution` someone else already set. Never touches another issuer. Nothing is deleted.
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "backend" / "data_quality" / "dispositions_v1.yaml"
BY = "dispositions_v1"
STORY = "13.8b"
VERDICTS = {"resolved": "resolved", "dismissed": "dismissed", "accepted": "needs_review"}
# Epic 13's render subjects (13.8a). Rows on any other issuer are never read or written.
TICKERS = ("CPB", "QSR", "ZTS", "OTEX", "SHOP", "CP", "BCE", "KO")
# XBRL monetary facts are filed to thousands, hundred-thousands or millions. Trailing
# zeros beyond a million say nothing about precision (4,000,000,000 is not "to the
# billion"), so the unit is capped there; a coarser cap would call real recasts rounding.
MAX_UNIT = 10**6


class Refusal(Exception):
    """A surprise. Nothing has been written."""


@dataclass(frozen=True)
class Entry:
    ticker: str
    issue_type: str
    concept: str
    fiscal_year: int
    values: tuple[str, ...]
    verdict: str
    cause: str
    evidence: str
    resolves_to: str | None = None

    @property
    def key(self) -> tuple:
        return (self.ticker, self.issue_type, self.concept, self.fiscal_year, self.values)


def _norm(value: str) -> str:
    """'5600000000.000000' and '5600000000' are the same figure."""
    try:
        number = Decimal(value)
        if not number.is_finite():
            raise ValueError("not finite")
        return format(number.normalize(), "f")
    except (InvalidOperation, ValueError, TypeError) as error:
        raise Refusal("candidate values must be finite decimal strings") from error


def _load_entries(path: Path) -> list[Entry]:
    raw = yaml.safe_load(path.read_text())
    entries = []
    for ticker, rows in raw["dispositions"].items():
        for r in rows:
            if r["verdict"] not in VERDICTS:
                raise Refusal(f"{ticker} FY{r['fiscal_year']} {r['concept']}: unknown verdict {r['verdict']!r}")
            if not r["cause"].strip() or not r["evidence"].strip():
                raise Refusal(f"{ticker}: cause and evidence must both be nonempty")
            entries.append(Entry(
                ticker=ticker, issue_type=r.get("issue_type", "ambiguous_selection"),
                concept=r["concept"], fiscal_year=int(r["fiscal_year"]),
                values=tuple(sorted(_norm(str(v)) for v in r["values"])),
                verdict=r["verdict"], cause=r["cause"].strip(), evidence=r["evidence"].strip(),
                resolves_to=_norm(str(r["resolves_to"])) if r.get("resolves_to") is not None else None,
            ))
    return entries


def load_entries(path: Path = SPEC) -> list[Entry]:
    try:
        return _load_entries(path)
    except (OSError, KeyError, TypeError, ValueError, AttributeError, yaml.YAMLError) as error:
        raise Refusal(f"invalid disposition spec: {type(error).__name__}") from error


def unit_of(value: Decimal) -> int:
    """The precision a filed figure was stated to: the largest power of ten, up to a
    million, that divides it."""
    n = abs(int(value))
    if n == 0 or value != int(value):
        return 1
    unit = 1
    while unit < MAX_UNIT and n % (unit * 10) == 0:
        unit *= 10
    return unit


def is_precision_pair(values: tuple[str, ...]) -> bool:
    """True when two values are ONE figure stated at two precisions: the finer one lies
    within half a unit of the coarser one (a tie counts, since a filer may round either
    way). Never true for one value, three values, or a pair at the same precision."""
    if len(values) != 2:
        return False
    a, b = (Decimal(v) for v in values)
    if a == b:
        return False
    coarse, fine = (a, b) if unit_of(a) > unit_of(b) else (b, a)
    unit = unit_of(coarse)
    if unit <= unit_of(fine):
        return False
    return abs(fine - coarse) * 2 <= unit


def mapping_version() -> str:
    from canonicalization.mappings.engine import MAPPING_VERSION

    return MAPPING_VERSION


ROWS = text(
    """
    select q.id, coalesce(i.ticker, i2.ticker) as ticker, q.issue_type, q.status, q.detail,
           coalesce(i.cik, i2.cik) as cik, q.created_at, q.accession_number, q.canonical_fact_id
    from data_quality_issues q
    left join filings f on f.accession_number = q.accession_number
    left join issuers i on i.cik = f.issuer_cik
    left join canonical_facts c on c.id = q.canonical_fact_id
    left join issuers i2 on i2.cik = c.issuer_cik
    where coalesce(i.ticker, i2.ticker) = any(:tickers)
      and (q.status = 'needs_review' or q.detail->'disposition'->>'by' = :by)
    order by 2, q.detail->>'fiscal_year', q.detail->>'canonical_concept'
    """
)

CURRENT = text(
    """
    select c.value from canonical_facts c
    where c.issuer_cik = :cik and c.canonical_concept = :concept and c.fiscal_year = :fy
      and c.mapping_version = :mv and not c.superseded
    """
)


@dataclass
class Row:
    id: object
    ticker: str
    issue_type: str
    status: str
    detail: dict
    cik: str
    created: date
    accession_number: str | None = None
    canonical_fact_id: object | None = None

    @property
    def key(self) -> tuple:
        d = self.detail
        values = tuple(sorted(_norm(str(v)) for v in d.get("values") or ()))
        return (self.ticker, self.issue_type, d.get("canonical_concept"), int(d.get("fiscal_year", -1)), values)


async def load_rows(session: AsyncSession) -> list[Row]:
    result = await session.execute(ROWS, {"tickers": list(TICKERS), "by": BY})
    return [Row(r.id, r.ticker, r.issue_type, r.status, dict(r.detail or {}), r.cik, r.created_at.date(),
                r.accession_number, r.canonical_fact_id)
            for r in result]


async def current_value(session: AsyncSession, cik: str, concept: str, fy: int, mv: str) -> str | None:
    values = (await session.execute(CURRENT, {"cik": cik, "concept": concept, "fy": fy, "mv": mv})).scalars().all()
    if len(values) > 1:
        raise Refusal(f"{cik} FY{fy} {concept}: {len(values)} live canonical rows at {mv}")
    return _norm(str(values[0])) if values else None


@dataclass
class Plan:
    row: Row
    entry: Entry
    status: str
    resolution: str
    current: str | None
    precision: bool
    changes: bool


def check_verdict(entry: Entry, current: str | None, precision: bool) -> str | None:
    """Why the evidence does NOT support this verdict, or None when it does."""
    if entry.verdict == "resolved":
        if entry.resolves_to is None:
            return "resolved needs resolves_to"
        if current != entry.resolves_to:
            return f"resolved, but the current mapping gives {current}, not {entry.resolves_to}"
    elif entry.verdict == "dismissed":
        if not precision:
            return "dismissed, but the values are not one figure at two precisions"
        if current is None:
            return "dismissed, but the concept-year does not resolve: the warning is the only explanation"
    return None


async def plan(session: AsyncSession, entries: list[Entry], today: date) -> list[Plan]:
    rows = await load_rows(session)
    if not rows:
        raise Refusal("no rows read for the eight filers; the check proves nothing")
    mv = mapping_version()
    by_key: dict[tuple, list[Row]] = {}
    for row in rows:
        by_key.setdefault(row.key, []).append(row)
    entry_keys = {e.key for e in entries}
    problems = [f"no entry for open row {r.key}" for r in rows if r.key not in entry_keys]
    if len(entry_keys) != len(entries):
        problems.append("the spec lists the same row twice")
    plans = []
    for entry in entries:
        matched = by_key.get(entry.key, [])
        if len(matched) != 1:
            problems.append(f"{entry.key}: matches {len(matched)} rows, expected 1")
            continue
        row = matched[0]
        current = await current_value(session, row.cik, entry.concept, entry.fiscal_year, mv)
        precision = is_precision_pair(entry.values)
        why = check_verdict(entry, current, precision)
        if why:
            problems.append(f"{entry.key}: {why}")
            continue
        status = VERDICTS[entry.verdict]
        # Reader-facing (the page renders it): plain language, no story numbers. The
        # story and spec are recorded in `detail.disposition` instead.
        resolution = entry.cause
        ours = (row.detail.get("disposition") or {}).get("by") == BY
        if not ours and "resolution" in row.detail:
            problems.append(f"{entry.key}: already carries someone else's resolution")
            continue
        if ours and row.status != status:
            problems.append(f"{entry.key}: status is {row.status}, this spec set {status}")
            continue
        if ours and (row.detail.get("resolution") != resolution
                     or row.detail["disposition"].get("verdict") != entry.verdict
                     or row.detail["disposition"].get("story") != STORY
                     or not row.detail["disposition"].get("decided")):
            problems.append(f"{entry.key}: already applied disposition differs; refusing to overwrite review")
            continue
        changes = not ours
        plans.append(Plan(row, entry, status, resolution, current, precision, changes))
    if problems:
        raise Refusal("\n".join(problems))
    return plans


async def apply(session: AsyncSession, plans: list[Plan], today: date) -> int:
    written = 0
    for p in plans:
        if not p.changes:
            continue
        extra = {
            "resolution": p.resolution,
            "disposition": {"verdict": p.entry.verdict, "story": STORY, "decided": today.isoformat(), "by": BY},
        }
        result = await session.execute(
            text("update data_quality_issues set status = :status, updated_at = now(), "
                 "detail = detail || cast(:extra as jsonb) where id = :id "
                 "and status = :old_status and detail = cast(:old_detail as jsonb) "
                 "and issue_type = :old_type "
                 "and accession_number is not distinct from :old_accession "
                 "and canonical_fact_id is not distinct from :old_fact"),
            {"status": p.status, "extra": json.dumps(extra), "id": p.row.id,
             "old_status": p.row.status, "old_detail": json.dumps(p.row.detail),
             "old_type": p.row.issue_type,
             "old_accession": p.row.accession_number, "old_fact": p.row.canonical_fact_id},
        )
        if result.rowcount != 1:
            raise Refusal(f"{p.entry.key}: changed after planning; update touched {result.rowcount} rows")
        written += 1
    return written


EVIDENCE = text(
    """
    select r.taxonomy, r.concept, r.value, r.dimensions, r.accession_number,
           r.period_start, r.period_end
    from raw_facts r join filings f on f.accession_number = r.accession_number
    where f.issuer_cik = :cik and r.value = cast(:value as numeric)
      and extract(year from r.period_end) = :fy
    order by r.concept, r.accession_number
    """
)


async def evidence(session: AsyncSession, since: date) -> int:
    """AC 7: the raw facts behind each value of every row raised since Epic 13 began.
    Reads the stored source, not a field the API always sets to null (2026-12-05)."""
    from app.models import Filing
    from canonicalization.canonicalize import _is_full_year_duration, _issuer_fye_day, _matches_fiscal_year_end
    from canonicalization.mappings.engine import MAPPING_RULES

    rows = [r for r in await load_rows(session) if r.created >= since]
    if not rows:
        print(f"FAIL evidence: no rows raised since {since}; the check proves nothing")
        return 1
    failed = 0
    for row in rows:
        concept = row.detail["canonical_concept"]
        values = row.detail.get("values") or ()
        if len(values) < 2:
            print(f"FAIL {row.ticker} FY{row.detail['fiscal_year']} {concept}: fewer than two candidate values")
            failed += 1
            continue
        rules = [r for r in MAPPING_RULES if r.canonical_concept == concept and row.cik not in r.excludes_issuers]
        filings = (await session.execute(select(Filing).where(Filing.issuer_cik == row.cik))).scalars().all()
        fye = _issuer_fye_day({f.accession_number: f for f in filings})
        for value in values:
            facts = (await session.execute(EVIDENCE, {"cik": row.cik, "value": value,
                                                      "fy": int(row.detail["fiscal_year"])})).all()
            # Equal numbers are not provenance: require a mapped source tag and an
            # eligible annual period. Deliberately DO NOT filter dimensions here:
            # that is the property this check must be able to falsify.
            facts = [f for f in facts if any(
                (f.taxonomy, f.concept) == (r.source_taxonomy, r.source_concept)
                and f.accession_number not in r.excludes_accessions for r in rules
            ) and _is_full_year_duration(f) and _matches_fiscal_year_end(f, fye)]
            label = f"{row.ticker} FY{row.detail['fiscal_year']} {row.detail['canonical_concept']} {_norm(value)}"
            if not facts:
                print(f"FAIL {label}: no eligible mapped annual raw fact carries this value")
                failed += 1
            for f in facts:
                dimensioned = bool(f.dimensions)
                failed += dimensioned
                print(f"{'FAIL' if dimensioned else 'PASS'} {label}: {f.concept} {f.accession_number} dimensions={f.dimensions}")
    print(f"evidence: {len(rows)} rows since {since}, {failed} failures")
    return int(bool(failed))


async def report(session: AsyncSession) -> int:
    """Task 1: every open row with the two facts a verdict rests on. Reads only."""
    rows = await load_rows(session)
    if not rows:
        print("FAIL report: no rows read for the eight filers")
        return 1
    mv = mapping_version()
    for r in rows:
        concept, fy = r.detail.get("canonical_concept"), int(r.detail.get("fiscal_year", -1))
        current = await current_value(session, r.cik, concept, fy, mv)
        values = tuple(sorted(_norm(str(v)) for v in r.detail.get("values") or ()))
        print(f"{r.ticker:5} FY{fy} {concept:28} {r.status:12} raised {r.created} "
              f"precision_pair={is_precision_pair(values)!s:5} current@{mv}={current} values={list(values)}")
    print(f"{len(rows)} rows")
    return 0


async def run(argv: list[str]) -> int:
    from app.db import get_sessionmaker

    do_apply = "--apply" in argv
    today = date.today()
    async with get_sessionmaker()() as session:
        try:
            if "--report" in argv:
                return await report(session)
            plans = await plan(session, load_entries(), today)
            # Evidence is a precondition, never a verdict emitted after commit.
            if "--evidence" in argv and await evidence(session, date(2026, 9, 8)):
                print("FAIL evidence: nothing written")
                return 1
            for p in plans:
                mark = ("WRITE" if do_apply else "would write") if p.changes else "unchanged"
                print(f"{mark} {p.row.ticker} FY{p.entry.fiscal_year} {p.entry.concept}: {p.entry.verdict} "
                      f"(precision pair={p.precision}, current={p.current})")
            pending = sum(p.changes for p in plans)
            if do_apply:
                written = await apply(session, plans, today)
                await session.commit()
                print(f"{len(plans)} rows dispositioned, {written} written")
            else:
                print(f"{len(plans)} rows matched, {pending} would change (dry run; APPLY=1 to write)")
        except Refusal as refusal:
            await session.rollback()
            print(f"FAIL REFUSED, nothing written:\n{refusal}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(sys.argv[1:])))
