"""Golden figures that belong to one brand or segment (Story 13.6a, SM-1).

`test_golden_dataset.py` reads company facts, which carry no members. This reads the
`dimensioned:` list in the same YAML and runs the real pipeline over company facts
plus Inline XBRL instances.

Two independent checks per figure:
  1. the FILING: the instance, read with the standard library, holds that value for
     exactly that context. An entry its fixture cannot reproduce asserts nothing.
  2. the STORE: the committed row and selected fields on its canonical member fact.
     The canonical fact's raw backlink is not audited here.

Story 13.6b adds what is NOT there, with the same two checks: a figure with a `reason`
is a brand-year stored as insufficient_data, and an entry with `absent` is a filer that
resolves nothing. Each proves the filing was read, and for `absent` stored, first.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BrandFigure, CanonicalMemberFact, Filing, IssuerSegmentKind, RawFact, SegmentPayload
from brands.impairment import FORMULA_VERSION as IMPAIRMENT_VERSION
from brands.store import DISCLOSURE_FORMULA_VERSION as DISCLOSURE_VERSION
from api.member_provenance import member_figure_out
from brands.store import FORMULA_VERSION as CARRYING_VERSION
from canonicalization.mappings import MAPPING_VERSION
from tests.conftest import requires_db

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
GOLDEN_FILE = TESTS / "golden" / "phase1_golden.yaml"

BRAND_AXIS = "us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis"
SEGMENT_AXIS = "us-gaap:StatementBusinessSegmentsAxis"

ENTRY_KEYS = {"ticker", "fixture", "instances"}  # plus `figures`, or `absent`
ABSENT_KEYS = {"segment_kind_reason", "segment_members", "dimensioned_facts"}
INSTANCE_KEYS = {"fixture", "accession", "fiscal_year"}
FIGURE_KEYS = {
    "store", "member_key", "figure", "fiscal_year", "period_end", "value", "unit",
    "accession", "axis", "member_as_filed", "filed_concept",
}  # plus `context` when the fact has more than one dimension
# A figure stored as insufficient_data: why, instead of how much.
NO_VALUE_KEYS = FIGURE_KEYS - {"value", "unit"} | {"reason", "level"}
# store -> (table, member column, figure column, axis column)
STORES = {
    "brand_figures": (BrandFigure, "brand_key", "figure", "source_axis"),
    "segment_payloads": (SegmentPayload, "member_key", "canonical_concept", "axis"),
}
BRAND_FORMULAS = {
    "carrying_value": CARRYING_VERSION,
    "impairment": IMPAIRMENT_VERSION,
    "ten_percent_or_less_disclosure": DISCLOSURE_VERSION,
}
XBRLI = "{http://www.xbrl.org/2003/instance}"
EXPLICIT_MEMBER = "{http://xbrl.org/2006/xbrldi}explicitMember"


def validate(entries) -> list[dict]:
    """The entries, or an AssertionError. Nothing may be misspelled, missing or empty."""
    assert entries, "no dimensioned golden entries"
    for entry in entries:
        keys = ENTRY_KEYS | ({"absent"} if "absent" in entry else {"figures"})
        assert set(entry) == keys, f"entry keys: {sorted(set(entry) ^ keys)}"
        assert entry["instances"], f"{entry['ticker']}: no instances"
        for instance in entry["instances"]:
            assert set(instance) == INSTANCE_KEYS, (
                f"instance keys: {sorted(set(instance) ^ INSTANCE_KEYS)}"
            )
        accessions = [i["accession"] for i in entry["instances"]]
        assert len(set(accessions)) == len(accessions), f"{entry['ticker']}: instance listed twice"
        if "absent" in entry:
            absent = entry["absent"]
            assert set(absent) == ABSENT_KEYS, f"absent keys: {sorted(set(absent) ^ ABSENT_KEYS)}"
            assert absent["dimensioned_facts"] > 0, f"{entry['ticker']}: absence proved by no facts"
            assert len(accessions) == 1, f"{entry['ticker']}: an absence reads one instance"
            continue
        assert entry["figures"], f"{entry['ticker']}: no figures"
        seen = set()
        for figure in entry["figures"]:
            # Either shape may give its fact's whole context (13.6b D-v; for a missing
            # figure, 13.6c: QSR's brand is a segment member, not its class member).
            if "reason" in figure:
                keys = NO_VALUE_KEYS | ({"context"} & set(figure))
                assert set(figure) == keys, f"figure keys: {sorted(set(figure) ^ keys)}"
                assert (figure["store"], figure["figure"]) == ("brand_figures", "impairment"), (
                    "only a brand impairment can be pinned as missing"
                )
                assert figure["level"] in ("brand", "filer_only"), f"unknown level {figure['level']!r}"
            else:
                keys = FIGURE_KEYS | ({"context"} & set(figure))
                assert set(figure) == keys, f"figure keys: {sorted(set(figure) ^ keys)}"
            context = _context(figure)
            assert figure["axis"] in context and figure["member_as_filed"] in context.values(), (
                f"context leaves out the figure's own axis or member: {context}"
            )
            assert figure["store"] in STORES, f"unknown store {figure['store']!r}"
            assert figure["accession"] in accessions, f"{figure['accession']} is not an instance"
            key = tuple(figure[k] for k in ("store", "member_key", "figure", "fiscal_year"))
            assert key not in seen, f"figure listed twice: {key}"
            seen.add(key)
    return entries


def load_entries() -> list[dict]:
    return validate(yaml.load(GOLDEN_FILE.read_text(), Loader=_GoldenLoader).get("dimensioned"))


class _GoldenLoader(yaml.SafeLoader):
    """Keep written decimal digits; the scalar harness keeps its own loader."""


def _decimal_scalar(loader, node) -> Decimal:
    return Decimal(loader.construct_scalar(node).replace("_", ""))


_GoldenLoader.add_constructor("tag:yaml.org,2002:float", _decimal_scalar)


def _amount(value) -> Decimal:
    return Decimal(str(value))


# --- check 1: the filing, read without ingestion/ ----------------------------


class Filed(NamedTuple):
    """One numeric fact as filed. `value` is None for a nil fact."""

    concept: str
    value: Decimal | None
    unit: str
    start: str | None
    end: str
    cik: str
    members: tuple[tuple[str, str], ...]  # sorted (axis, member) pairs
    readable: bool  # False when the context holds anything but explicit members


def read_filing(path: Path) -> list[Filed]:
    prefixes: dict[str, str] = {}
    root = None
    for event, item in ElementTree.iterparse(path, events=("start-ns", "start")):
        if event == "start-ns":
            prefixes.setdefault(item[1], item[0])
        elif root is None:
            root = item

    def local(element) -> str:
        return element.tag.rsplit("}", 1)[-1]

    contexts, units = {}, {}
    for element in root:
        if local(element) == "unit":
            measures = [m.text.strip() for m in element.iter() if local(m) == "measure"]
            units[element.get("id")] = "/".join(m.removeprefix("iso4217:") for m in measures)
        if element.tag != f"{XBRLI}context":
            continue
        containers = element.findall(f"{XBRLI}entity/{XBRLI}segment") + element.findall(f"{XBRLI}scenario")
        text = {local(m): (m.text or "").strip() for m in element.iter()}
        contexts[element.get("id")] = {
            "start": text.get("startDate"),
            "end": text.get("instant") or text["endDate"],
            "cik": text["identifier"],
            "members": tuple(sorted(
                (m.get("dimension") or "", (m.text or "").strip())
                for container in containers for m in container
            )),
            # A single recognized dimension does not prove the context is otherwise
            # unqualified. XBRL 2.1 also permits non-dimensional XML here. Say so,
            # rather than repeating ingestion's assumption that it can be ignored.
            "readable": not any(_has_other_context_content(c) for c in containers),
        }

    facts = []
    for fact in root:
        if fact.get("unitRef") is None:
            continue
        uri, name = fact.tag[1:].split("}")
        facts.append(Filed(
            concept=f"{prefixes[uri]}:{name}",
            value=Decimal(fact.text) if (fact.text or "").strip() else None,
            unit=units[fact.get("unitRef")],
            **contexts[fact.get("contextRef")],
        ))
    return facts


def _context(figure: dict) -> dict[str, str]:
    """Every dimension of the figure's fact. One pair unless the entry says otherwise."""
    return figure.get("context", {figure["axis"]: figure["member_as_filed"]})


def filed_values(path: Path, cik: str, figure: dict) -> set[tuple[Decimal | None, str]]:
    """(value, unit) of every fact for this concept, period end, and EXACTLY this context."""
    members = tuple(sorted(_context(figure).items()))
    return {
        (f.value, f.unit)
        for f in read_filing(path)
        if f.readable
        and (f.concept, f.members, f.end, f.cik)
        == (figure["filed_concept"], members, figure["period_end"], cik)
    }


def _has_other_context_content(container: ElementTree.Element) -> bool:
    return bool((container.text or "").strip()) or any(
        m.tag != EXPLICIT_MEMBER or len(m) or (m.tail or "").strip()
        for m in container
    )


def assert_fixture_has_filings(entry: dict) -> None:
    payload = json.loads((FIXTURES / entry["fixture"]).read_text())
    accessions = {
        record["accn"]
        for taxonomy in payload.get("facts", {}).values()
        for concept in taxonomy.values()
        for records in concept.get("units", {}).values()
        for record in records
        if "accn" in record
    }
    for instance in entry["instances"]:
        assert instance["accession"] in accessions, (
            f"{entry['fixture']} has no facts from {instance['accession']}"
        )


def assert_no_charge_filed(path: Path, cik: str, figure: dict) -> None:
    """The filing supports this missing impairment, and for the stated level.

    "Not found" is also what a misspelled member or concept gives, so the brand and the
    concept must both be there for that period before the absence counts.
    """
    label = f"{figure['member_key']} FY{figure['fiscal_year']}"
    # Store years follow the fact's period end, not the accession's filing year.
    assert date.fromisoformat(figure["period_end"]).year == figure["fiscal_year"], (
        f"{label}: period end {figure['period_end']} belongs to another year"
    )
    facts = read_filing(path)
    assert all(f.readable and f.cik == cik for f in facts), f"{label}: a context cannot be read"
    # The brand is the member on the figure's own axis. That is `member_as_filed`, except
    # where the entry gives a context: QSR's brand is its segment member (13.6c).
    context = _context(figure)
    brand = (figure["axis"], context[figure["axis"]])
    now = [f for f in facts if f.end == figure["period_end"]]
    assert any(set(context.items()) <= set(f.members) for f in now), (
        f"{label}: the filing never names {context}"
    )
    reported = [f for f in now if f.concept == figure["filed_concept"]]
    assert reported, f"{label}: the filing reports no {figure['filed_concept']}"

    # Any impairment concept, not only the one named: a charge may move to another tag.
    impairments = [f for f in facts if "impair" in f.concept.lower()]
    charged = [f for f in impairments if f.end == figure["period_end"] and brand in f.members]
    assert not charged, f"{label}: the filing charges it {charged}"
    # On ANY axis of the brand's context: a charge by segment or by class is per brand.
    per_brand = [f for f in impairments if set(context) & set(dict(f.members))]
    if figure["level"] == "brand":
        assert set(per_brand) & set(reported), f"{label}: no other brand is charged"
    else:
        assert not per_brand, f"{label}: the filing does charge brands {per_brand}"
        assert all(not f.members for f in reported), f"{label}: not a company-wide figure"


def assert_filer_absence_filed(entry: dict, cik: str) -> None:
    """The filing has dimensioned facts, no brand class member, and only these segments."""
    absent, (instance,) = entry["absent"], entry["instances"]
    facts = read_filing(FIXTURES / instance["fixture"])
    assert all(f.readable and f.cik == cik for f in facts), f"{entry['ticker']}: a context cannot be read"
    # Distinct, because a filing repeats a fact in several tables and the store does not.
    count = len({f for f in facts if f.members and f.value is not None})
    assert count == absent["dimensioned_facts"], (
        f"{entry['ticker']}: the filing has {count} dimensioned facts"
    )
    on = {axis: {m for f in facts for a, m in f.members if a == axis} for axis in (BRAND_AXIS, SEGMENT_AXIS)}
    assert not on[BRAND_AXIS], f"{entry['ticker']}: the filing names brands {on[BRAND_AXIS]}"
    assert on[SEGMENT_AXIS] == set(absent["segment_members"]), (
        f"{entry['ticker']}: the filing's segments are {on[SEGMENT_AXIS]}"
    )


def assert_filed(entry: dict, cik: str, figure: dict) -> None:
    (instance,) = [i for i in entry["instances"] if i["accession"] == figure["accession"]]
    if "reason" in figure:
        assert_no_charge_filed(FIXTURES / instance["fixture"], cik, figure)
        return
    found = filed_values(FIXTURES / instance["fixture"], cik, figure)
    assert found == {(_amount(figure["value"]), figure["unit"])}, (
        f"{entry['ticker']} {figure['member_key']} FY{figure['fiscal_year']}: "
        f"the filing says {found or 'nothing'}"
    )


# --- check 2: what the pipeline stored ---------------------------------------


async def assert_stored(session: AsyncSession, cik: str, figure: dict) -> None:
    table, member_column, figure_column, axis_column = STORES[figure["store"]]
    label = f"{figure['store']} {figure['member_key']} {figure['figure']} FY{figure['fiscal_year']}"
    query = select(table).where(
        table.issuer_cik == cik,
        getattr(table, member_column) == figure["member_key"],
        getattr(table, figure_column) == figure["figure"],
        table.fiscal_year == figure["fiscal_year"],
        table.mapping_version == MAPPING_VERSION,
    )
    if table is BrandFigure:
        assert figure["figure"] in BRAND_FORMULAS, f"{label}: unknown brand figure"
        query = query.where(BrandFigure.formula_version == BRAND_FORMULAS[figure["figure"]])
    rows = (await session.execute(query)).scalars().all()
    assert len(rows) == 1, f"{label}: expected one row, found {len(rows)}"
    (row,) = rows
    if "reason" in figure:
        want = ("insufficient_data", figure["reason"], figure["level"], figure["axis"], None, None, None)
        got = (row.status, row.reason, row.level, row.source_axis, row.value, row.unit,
               row.source_member_fact_id)
        assert got == want, f"{label}: (stored, golden) differ on {(got, want)}"
        # No value, so nothing to cite: the API shows the reason, never a citation.
        out = await member_figure_out(session, row)
        assert (out.value, out.reason, out.provenance) == (None, figure["reason"], None), (
            f"{label}: a missing figure is served as {out}"
        )
        # A missing charge has no source fact. Its brand must still be the brand
        # whose carrying-value evidence the filing check names, not a different
        # brand with the same missing-data reason.
        identities = (await session.execute(
            select(CanonicalMemberFact).join(
                BrandFigure, BrandFigure.source_member_fact_id == CanonicalMemberFact.id,
            ).where(
                BrandFigure.issuer_cik == cik,
                BrandFigure.brand_key == figure["member_key"],
                BrandFigure.figure == "carrying_value",
                BrandFigure.fiscal_year == figure["fiscal_year"],
                BrandFigure.mapping_version == MAPPING_VERSION,
                BrandFigure.formula_version == CARRYING_VERSION,
            )
        )).scalars().all()
        assert len(identities) == 1, f"{label}: expected one filed carrying identity, found {len(identities)}"
        (identity_source,) = identities
        assert identity_source.dimensions == _context(figure), (
            f"{label}: identity context differs: {identity_source.dimensions}, {_context(figure)}"
        )
        return
    assert row.status == "ok", f"{label}: {row.status} ({row.reason})"
    source = await session.get(CanonicalMemberFact, row.source_member_fact_id)
    assert source is not None, f"{label}: cites no filed fact"

    want = {
        "value": _amount(figure["value"]),
        "unit": figure["unit"],
        "period_end": figure["period_end"],
        "axis": figure["axis"],
        "source value": _amount(figure["value"]),
        "accession": figure["accession"],
        "member_as_filed": figure["member_as_filed"],
        "source dimensions": _context(figure),
    }
    got = {
        "value": row.value,
        "unit": row.unit,
        "period_end": row.period_end.isoformat(),
        "axis": getattr(row, axis_column),
        "source value": source.value,
        "accession": source.accession_number,
        "member_as_filed": source.member_as_filed,
        "source dimensions": source.dimensions,
    }
    if table is SegmentPayload:  # carries its own copy of the citation
        want |= {"row accession": figure["accession"], "row member": figure["member_as_filed"]}
        got |= {"row accession": row.accession_number, "row member": row.member_as_filed}
    wrong = {k: (got[k], want[k]) for k in want if got[k] != want[k]}
    assert not wrong, f"{label}: (stored, golden) differ on {wrong}"
    await assert_cited(session, row, figure, label)


async def assert_cited(session: AsyncSession, row, figure: dict, label: str) -> None:
    """Story 13.7a: what the API would cite equals the entry's hand-read literals.

    The member is the one the entry's context gives on the figure's axis: for QSR the
    brand (qsr:TimHortonsMember), not `member_as_filed` (the trade-names class).
    """
    out = await member_figure_out(session, row)
    assert out.provenance is not None, f"{label}: the API could not cite it ({out.reason})"
    p, context = out.provenance, _context(figure)
    want = {
        "value": float(_amount(figure["value"])),
        "unit": figure["unit"],
        "accession": figure["accession"],
        "period_end": figure["period_end"],
        "xbrl_concept": figure["filed_concept"],
        "axis": figure["axis"],
        "member": context[figure["axis"]],
        "dimensions": context,
    }
    got = {
        "value": out.value,
        "unit": out.unit,
        "accession": p.accession_number,
        "period_end": p.period_end,
        "xbrl_concept": p.member.xbrl_concept,
        "axis": p.member.axis,
        "member": p.member.member,
        "dimensions": p.member.dimensions,
    }
    mismatched = {k: (got[k], want[k]) for k in want if got[k] != want[k]}
    assert not mismatched, f"{label}: (cited, golden) differ on {mismatched}"


async def assert_filer_absence_stored(session: AsyncSession, cik: str, entry: dict) -> None:
    """The filing's facts were stored, and still nothing resolved, in any year or version."""
    absent, (instance,) = entry["absent"], entry["instances"]
    facts = (
        await session.execute(
            select(RawFact).join(Filing).where(
                RawFact.accession_number == instance["accession"], RawFact.source == "inline_xbrl",
                Filing.issuer_cik == cik,
            )
        )
    ).scalars().all()
    facts = [f for f in facts if f.dimensions]
    stored = len(facts)
    assert stored == absent["dimensioned_facts"], (
        f"{entry['ticker']}: stored {stored} of {absent['dimensioned_facts']} dimensioned facts"
    )
    # Equal counts do not prove these are the filing's facts. Compare the semantic
    # contents with the separate XML reader, without ingestion's parser or hash.
    expected = {
        f for f in read_filing(FIXTURES / instance["fixture"])
        if f.members and f.value is not None
    }
    found = {
        Filed(
            concept=f"{f.taxonomy}:{f.concept}",
            value=_amount(f.value) if f.value is not None else None,
            unit=f.unit,
            start=f.period_start.isoformat() if f.period_start else None,
            end=f.period_end.isoformat() if f.period_end else "",
            cik=cik,
            members=tuple(sorted(f.dimensions.items())),
            readable=True,
        )
        for f in facts
    }
    assert found == expected, (
        f"{entry['ticker']}: stored {stored} of {absent['dimensioned_facts']} dimensioned facts; "
        f"facts differ: missing {expected - found}, unexpected {found - expected}"
    )
    for table in (BrandFigure, SegmentPayload):
        rows = (await session.execute(select(table).where(table.issuer_cik == cik))).scalars().all()
        assert not rows, f"{entry['ticker']}: {len(rows)} rows now in {table.__tablename__}"
    kinds = (
        await session.execute(select(IssuerSegmentKind).where(IssuerSegmentKind.issuer_cik == cik))
    ).scalars().all()
    got = [(k.status, k.kind, k.reason_code) for k in kinds]
    assert got == [("insufficient_data", None, absent["segment_kind_reason"])], (
        f"{entry['ticker']}: segment kind is {got}"
    )


async def run_entry(db_session: AsyncSession, entry: dict) -> str:
    """The production pipeline over this entry's fixtures. Returns the CIK."""
    from ingestion.inline_xbrl import parse_instance
    from pipeline.run import run_issuer

    summary = await run_issuer(
        db_session,
        json.loads((FIXTURES / entry["fixture"]).read_text()),
        ticker=entry["ticker"],
        inline_filings=[
            (
                i["accession"],
                parse_instance(
                    (FIXTURES / i["fixture"]).read_text(),
                    accession_number=i["accession"],
                    fiscal_year=i["fiscal_year"],
                ),
            )
            for i in entry["instances"]
        ],
    )
    return summary["cik"]


# --- the tests ---------------------------------------------------------------


async def test_run_entry_forwards_every_declared_instance(tmp_path, monkeypatch) -> None:
    from ingestion import inline_xbrl
    from pipeline import run

    company = tmp_path / "company.json"
    company.write_text('{"cik": 16732}')
    first, second = tmp_path / "first.xml", tmp_path / "second.xml"
    first.write_text("first filing")
    second.write_text("second filing")
    entry = {
        "ticker": "CPB", "fixture": str(company),
        "instances": [
            {"fixture": str(first), "accession": "0000016732-24-000130", "fiscal_year": 2024},
            {"fixture": str(second), "accession": "0000016732-25-000112", "fiscal_year": 2025},
        ],
    }
    parsed, written = [], []
    session = object()

    def parse(document, *, accession_number, fiscal_year):
        parsed.append((document, accession_number, fiscal_year))
        return [document]

    async def write(actual_session, payload, **kwargs):
        assert actual_session is session
        written.append((payload, kwargs))
        return {"cik": "0000016732"}

    monkeypatch.setattr(inline_xbrl, "parse_instance", parse)
    monkeypatch.setattr(run, "run_issuer", write)
    assert await run_entry(session, entry) == "0000016732"
    assert parsed == [
        ("first filing", "0000016732-24-000130", 2024),
        ("second filing", "0000016732-25-000112", 2025),
    ]
    assert written == [({"cik": 16732}, {"ticker": "CPB", "inline_filings": [
        ("0000016732-24-000130", ["first filing"]),
        ("0000016732-25-000112", ["second filing"]),
    ]})]


def _fractional_entry(tmp_path, monkeypatch, literal):
    original = (FIXTURES / "cpb_instance.xml").read_text()
    xml = tmp_path / "fraction.xml"
    xml.write_text(original.replace(">470000000<", f">{literal}<"))
    entries = [e for e in load_entries() if e["ticker"] == "CPB"]
    assert len(entries) == 1
    entry = copy.deepcopy(entries[0])
    figures = [f for f in entry["figures"] if (
        f["store"], f["member_key"], f["figure"], f["fiscal_year"]
    ) == ("brand_figures", "snyders_of_hanover", "carrying_value", 2025)]
    assert len(figures) == 1
    entry["figures"] = figures
    instances = [i for i in entry["instances"] if i["accession"] == figures[0]["accession"]]
    assert len(instances) == 1
    entry["instances"] = instances
    instances[0]["fixture"] = str(xml)
    figures[0]["value"] = "__review_fraction__"
    text = yaml.safe_dump({"dimensioned": [entry]})
    assert text.count("value: __review_fraction__\n") == 1
    text = text.replace("value: __review_fraction__\n", f"value: {literal}\n")
    golden = tmp_path / "golden.yaml"
    golden.write_text(text)
    monkeypatch.setitem(globals(), "GOLDEN_FILE", golden)
    entries = [e for e in load_entries() if e["ticker"] == "CPB"]
    assert len(entries) == 1
    figures = [f for f in entries[0]["figures"] if (
        f["store"], f["member_key"], f["figure"], f["fiscal_year"]
    ) == ("brand_figures", "snyders_of_hanover", "carrying_value", 2025)]
    assert len(figures) == 1
    return entries[0], figures[0]


@pytest.mark.parametrize("literal, expected", [
    ("0.1", Decimal("0.1")),
    ("470000000.12", Decimal("470000000.12")),
    ("1234567890123456.123456", Decimal("1234567890123456.123456")),
])
def test_golden_decimal_lexemes_are_preserved(tmp_path, monkeypatch, literal, expected) -> None:
    entry, figure = _fractional_entry(tmp_path, monkeypatch, literal)
    assert figure["value"] == expected
    assert_filed(entry, "0000016732", figure)


@requires_db
async def test_fractional_golden_value_matches_filing_and_store(db_session, tmp_path, monkeypatch) -> None:
    entry, figure = _fractional_entry(tmp_path, monkeypatch, "0.1")
    assert figure["value"] == Decimal("0.1")
    cik = await run_entry(db_session, entry)
    assert_filed(entry, cik, figure)
    async with AsyncSession(bind=db_session.bind) as committed:
        await assert_stored(committed, cik, figure)


@pytest.mark.parametrize("location, extension", [
    ("segment", '<review:subset xmlns:review="http://review.example/qualifier">domestic</review:subset>'),
    ("scenario", '<review:subset xmlns:review="http://review.example/qualifier">domestic</review:subset>'),
    ("segment", "domestic"),
    ("segment", '<xbrldi:explicitMember dimension="us-gaap:FairValueByMeasurementFrequencyAxis">us-gaap:FairValueMeasurementsNonrecurringMember</xbrldi:explicitMember>'),
])
def test_independent_reader_rejects_context_qualifiers(tmp_path, location, extension) -> None:
    entries = [e for e in load_entries() if e["ticker"] == "CPB"]
    assert len(entries) == 1
    figures = [f for f in entries[0]["figures"] if (
        f["store"], f["member_key"], f["figure"], f["fiscal_year"]
    ) == ("brand_figures", "snyders_of_hanover", "carrying_value", 2025)]
    assert len(figures) == 1
    (figure,) = figures
    original_path = FIXTURES / "cpb_instance.xml"
    assert filed_values(original_path, "0000016732", figure) == {(Decimal("470000000"), "USD")}
    original = original_path.read_text()
    start = original.index('<ns0:context id="c-73">')
    end = original.index("</ns0:context>", start)
    context = original[start:end]
    if location == "segment":
        changed = context.replace("<ns0:segment>", "<ns0:segment>" + extension, 1)
    else:
        changed = context + f"<ns0:scenario>{extension}</ns0:scenario>"
    path = tmp_path / "qualified.xml"
    path.write_text(original[:start] + changed + original[end:])
    assert filed_values(path, "0000016732", figure) == set()


@requires_db
async def test_dimensioned_figures_match_golden(db_session) -> None:
    for entry in load_entries():
        assert_fixture_has_filings(entry)
        cik = await run_entry(db_session, entry)
        # A second connection: only committed rows count.
        async with AsyncSession(bind=db_session.bind) as committed:
            if "absent" in entry:
                assert_filer_absence_filed(entry, cik)
                await assert_filer_absence_stored(committed, cik, entry)
                continue
            for figure in entry["figures"]:
                assert_filed(entry, cik, figure)
                await assert_stored(committed, cik, figure)


# field -> (replacement per store, checks that must reject it)
CORRUPTIONS = {
    "value": ({"brand_figures": 470000001, "segment_payloads": 6050000001}, "filed stored"),
    "fiscal_year": ({"brand_figures": 2024, "segment_payloads": 2024}, "stored"),
    "period_end": ({"brand_figures": "2024-07-28", "segment_payloads": "2024-07-28"}, "filed stored"),
    "member_key": ({"brand_figures": "raos", "segment_payloads": "snacks"}, "stored"),
    "member_as_filed": (
        {"brand_figures": "cpb:TrademarksRaosMember", "segment_payloads": "cpb:SnacksMember"},
        "filed stored",
    ),
    "unit": ({"brand_figures": "CAD", "segment_payloads": "CAD"}, "filed stored"),
    "accession": (
        {"brand_figures": "0000016732-24-000130", "segment_payloads": "0000016732-24-000130"},
        "stored",
    ),
}


@requires_db
async def test_a_corrupted_dimensioned_figure_is_rejected(db_session) -> None:
    """The guard bites: each wrong field fails the SAME checks the real entry passes."""
    (entry,) = [e for e in load_entries() if e["ticker"] == "CPB"]
    cik = await run_entry(db_session, entry)
    # These proof figures deliberately differ between years (D-r). Additional
    # valid figures such as Rao's must not silently replace the controls.
    proof_keys = {("brand_figures", "snyders_of_hanover", "carrying_value"),
                  ("segment_payloads", "meals_beverages", "segment_revenue")}
    fy2025 = {f["store"]: f for f in entry["figures"]
              if f["fiscal_year"] == 2025 and (f["store"], f["member_key"], f["figure"]) in proof_keys}
    assert set(fy2025) == {"brand_figures", "segment_payloads"}
    async with AsyncSession(bind=db_session.bind) as committed:
        for store, honest in fy2025.items():
            assert_filed(entry, cik, honest)
            await assert_stored(committed, cik, honest)
            for field, (replacements, checks) in CORRUPTIONS.items():
                corrupt = {**honest, field: replacements[store]}
                assert corrupt != honest
                with pytest.raises(AssertionError, match="differ on"):
                    await assert_stored(committed, cik, corrupt)
                if "filed" in checks:
                    with pytest.raises(AssertionError, match="the filing says"):
                        assert_filed(entry, cik, corrupt)
            # A member nobody filed matches no row, and that is a failure too.
            with pytest.raises(AssertionError, match="expected one row, found 0"):
                await assert_stored(committed, cik, {**honest, "member_key": "nobody"})


@requires_db
async def test_corruption_controls_allow_additional_valid_figures(db_session, monkeypatch) -> None:
    entries = copy.deepcopy(load_entries())
    matches = [e for e in entries if e["ticker"] == "CPB"]
    assert len(matches) == 1
    (entry,) = matches
    raos = {
        "store": "brand_figures", "member_key": "raos", "figure": "carrying_value",
        "fiscal_year": 2025, "period_end": "2025-08-03", "value": 1470000000, "unit": "USD",
        "accession": "0000016732-25-000112",
        "axis": "us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis",
        "member_as_filed": "cpb:TrademarksRaosMember",
        "filed_concept": "us-gaap:IndefiniteLivedIntangibleAssetsExcludingGoodwill",
    }
    entry["figures"].append(raos)
    validate(entries)
    monkeypatch.setitem(globals(), "load_entries", lambda: entries)
    await test_a_corrupted_dimensioned_figure_is_rejected(db_session)
    # Prove the added figure is valid, rather than excusing an invalid entry.
    assert_filed(entry, "0000016732", raos)
    async with AsyncSession(bind=db_session.bind) as committed:
        await assert_stored(committed, "0000016732", raos)


def _entry(ticker: str) -> dict:
    entries = [e for e in load_entries() if e["ticker"] == ticker]
    assert len(entries) == 1, f"{len(entries)} entries for {ticker}"
    return copy.deepcopy(entries[0])


def _figure(entry: dict, member_key: str, figure: str, fiscal_year: int) -> dict:
    wanted = (member_key, figure, fiscal_year)
    found = [f for f in entry["figures"] if (f["member_key"], f["figure"], f["fiscal_year"]) == wanted]
    assert len(found) == 1, f"{len(found)} figures for {wanted}"
    return found[0]


def test_every_us_gaap_filer_in_the_epic_is_pinned() -> None:
    shape = {e["ticker"]: "absent" if "absent" in e else "figures" for e in load_entries()}
    assert shape == {
        "CPB": "figures", "QSR": "figures", "ZTS": "figures",
        "OTEX": "absent", "SHOP": "absent", "CP": "absent",
    }


@requires_db
async def test_a_wrong_context_is_rejected(db_session) -> None:
    entry = _entry("QSR")
    cik = await run_entry(db_session, entry)
    honest = _figure(entry, "tim_hortons", "carrying_value", 2025)
    wrong_brand = {**honest["context"], SEGMENT_AXIS: "qsr:BurgerKingMember"}
    only_class = {BRAND_AXIS: "us-gaap:TradeNamesMember"}
    async with AsyncSession(bind=db_session.bind) as committed:
        assert_filed(entry, cik, honest)
        await assert_stored(committed, cik, honest)
        for context in (wrong_brand, only_class):
            corrupt = {**honest, "context": context}
            with pytest.raises(AssertionError, match="the filing says"):
                assert_filed(entry, cik, corrupt)
            with pytest.raises(AssertionError, match="source dimensions"):
                await assert_stored(committed, cik, corrupt)


@requires_db
async def test_a_wrong_missing_figure_is_rejected(db_session) -> None:
    entry = _entry("CPB")
    cik = await run_entry(db_session, entry)
    honest = _figure(entry, "kettle", "impairment", 2025)
    snyders = {"member_key": "snyders_of_hanover", "member_as_filed": "cpb:TrademarksSnydersOfHanoverMember"}
    async with AsyncSession(bind=db_session.bind) as committed:
        assert_filed(entry, cik, honest)
        await assert_stored(committed, cik, honest)
        for change in (
            {"reason": "filer_tags_no_impairment"}, {"level": "filer_only"}, {"axis": SEGMENT_AXIS}, snyders,
        ):
            with pytest.raises(AssertionError, match="differ on"):
                await assert_stored(committed, cik, {**honest, **change})
    for change, message in (
        (snyders, "the filing charges it"),
        ({"level": "filer_only"}, "the filing does charge brands"),
        ({"member_as_filed": "cpb:TrademarksKettelMember"}, "the filing never names"),
        ({"filed_concept": "us-gaap:ImpairmentOfNothing"}, "the filing reports no"),
    ):
        with pytest.raises(AssertionError, match=message):
            assert_filed(entry, cik, {**honest, **change})


def test_a_company_wide_impairment_is_not_a_brand_or_segment_one(tmp_path) -> None:
    entry = _entry("ZTS")
    honest = _figure(entry, "brands", "impairment", 2025)
    assert_filed(entry, "0001555280", honest)
    with pytest.raises(AssertionError, match="no other brand is charged"):
        assert_filed(entry, "0001555280", {**honest, "level": "brand"})
    # The same 5M charge moved to c-126, a United States segment context for FY2025.
    text = (FIXTURES / "zts_instance.xml").read_text()
    filed = '<us-gaap:ImpairmentOfIntangibleAssetsExcludingGoodwill contextRef="c-1" '
    assert text.count(filed) == 1
    path = tmp_path / "segment_charge.xml"
    path.write_text(text.replace(filed, filed.replace('"c-1"', '"c-126"')))
    entry["instances"][0]["fixture"] = str(path)
    with pytest.raises(AssertionError, match="not a company-wide figure"):
        assert_filed(entry, "0001555280", honest)


def test_qsrs_missing_impairment_reads_the_brand_from_its_context(tmp_path) -> None:
    """Story 13.6c: QSR's brand is its segment member, beside the trade-names class.

    Without the context, the harness would look for (segment axis, TradeNamesMember),
    which no filed fact carries. A charge on the brand or on either axis must still fail.
    """
    cik = "0001618756"
    entry = _entry("QSR")
    honest = _figure(entry, "tim_hortons", "impairment", 2025)
    assert_filed(entry, cik, honest)
    without_context = {k: v for k, v in honest.items() if k != "context"}
    with pytest.raises(AssertionError, match="the filing never names"):
        assert_filed(entry, cik, without_context)

    text = (FIXTURES / "qsr_instance.xml").read_text()
    filed = '<us-gaap:GoodwillAndIntangibleAssetImpairment contextRef="c-1" '
    assert text.count(filed) == 1
    moved = text.replace(filed, filed.replace('"c-1"', '"c-58"'))  # Tim Hortons, 2025-12-31
    block = re.search(r'<ns0:context id="c-58">.*?</ns0:context>', moved, re.S).group(0)
    assert SEGMENT_AXIS in block and BRAND_AXIS not in block
    class_only = block.replace(
        f'dimension="{SEGMENT_AXIS}">qsr:TimHortonsMember', f'dimension="{BRAND_AXIS}">us-gaap:TradeNamesMember'
    )
    other = '<us-gaap:GainLossOnSalesOfAssetsAndAssetImpairmentCharges contextRef="c-1" '
    assert text.count(other) == 1
    # Keep the named company-wide concept intact. A DIFFERENT impairment-named
    # fact on the class axis must be caught by per_brand, not by the later check
    # that the named reported concept is company-wide.
    class_fact = text.replace(block, class_only).replace(other, other.replace('"c-1"', '"c-58"'))
    for name, variant, message in (
        ("brand_charge.xml", moved, "the filing charges it"),
        ("class_charge.xml", class_fact, "the filing does charge brands"),
    ):
        path = tmp_path / name
        path.write_text(variant)
        entry["instances"][0]["fixture"] = str(path)
        with pytest.raises(AssertionError, match=message):
            assert_filed(entry, cik, honest)


@requires_db
async def test_a_missing_brand_cannot_borrow_another_brands_context(db_session) -> None:
    entry = _entry("QSR")
    cik = await run_entry(db_session, entry)
    for year in (2025, 2024):
        figure = _figure(entry, "tim_hortons", "impairment", year)
        assert_filed(entry, cik, figure)
        await assert_stored(db_session, cik, figure)
        corrupt = {**figure, "context": {**figure["context"], SEGMENT_AXIS: "qsr:BurgerKingMember"}}
        # Burger King is really in the filing: the bridge to the stored brand,
        # rather than a misspelled or nonexistent context, must reject it.
        assert_filed(entry, cik, corrupt)
        with pytest.raises(AssertionError, match="identity context differs"):
            await assert_stored(db_session, cik, corrupt)


@requires_db
async def test_the_golden_check_reads_current_rows_beside_retained_v1(db_session) -> None:
    from brands.impairment import materialize_brand_impairments

    entry = _entry("QSR")
    cik = await run_entry(db_session, entry)
    await materialize_brand_impairments(db_session, cik, formula_version="brand_impairment_v1")
    rows = (await db_session.execute(select(BrandFigure).where(
        BrandFigure.issuer_cik == cik, BrandFigure.brand_key == "tim_hortons",
        BrandFigure.figure == "impairment", BrandFigure.fiscal_year == 2025,
        BrandFigure.mapping_version == MAPPING_VERSION,
    ))).scalars().all()
    assert len(rows) == 2
    assert {(r.formula_version, r.level, r.reason) for r in rows} == {
        ("brand_impairment_v1", "none", "filer_tags_no_impairment"),
        (IMPAIRMENT_VERSION, "filer_only", "impairment_reported_only_at_filer_level"),
    }
    await assert_stored(db_session, cik, _figure(entry, "tim_hortons", "impairment", 2025))


@requires_db
async def test_a_brand_figure_under_another_formula_is_not_current(db_session) -> None:
    entry = _entry("QSR")
    cik = await run_entry(db_session, entry)
    rows = (await db_session.execute(select(BrandFigure).where(
        BrandFigure.issuer_cik == cik, BrandFigure.brand_key == "tim_hortons",
        BrandFigure.figure == "impairment", BrandFigure.fiscal_year == 2025,
        BrandFigure.mapping_version == MAPPING_VERSION,
    ))).scalars().all()
    assert len(rows) == 1
    rows[0].formula_version = "review_wrong_version"
    await db_session.flush()
    with pytest.raises(AssertionError, match="expected one row, found 0"):
        await assert_stored(db_session, cik, _figure(entry, "tim_hortons", "impairment", 2025))


@pytest.mark.parametrize("ticker, cik, member", [
    ("CPB", "0000016732", "kettle"),
    ("ZTS", "0001555280", "brands"),
    ("QSR", "0001618756", "tim_hortons"),
])
def test_a_missing_figure_cannot_borrow_another_year(ticker, cik, member) -> None:
    entry = _entry(ticker)
    figure = _figure(entry, member, "impairment", 2025)
    assert_filed(entry, cik, figure)
    with pytest.raises(AssertionError, match="belongs to another year"):
        assert_filed(entry, cik, {**figure, "fiscal_year": 2024})


# A context qualified by something other than a member.
UNREADABLE = ("</ns0:segment>", '<r:x xmlns:r="http://review.example/q">y</r:x></ns0:segment>')


def test_an_absence_does_not_skip_a_context_it_cannot_read(tmp_path) -> None:
    """For a value, skipping is safe: nothing is found. For an absence it hides the evidence."""
    missing = _entry("ZTS")
    figure = _figure(missing, "brands", "impairment", 2025)
    absent = _entry("OTEX")
    for entry, check in (
        (missing, lambda: assert_filed(missing, "0001555280", figure)),
        (absent, lambda: assert_filer_absence_filed(absent, "0001002638")),
    ):
        check()
        text = (FIXTURES / entry["instances"][0]["fixture"]).read_text()
        assert UNREADABLE[0] in text
        path = tmp_path / f"{entry['ticker']}.xml"
        path.write_text(text.replace(*UNREADABLE, 1))
        entry["instances"][0]["fixture"] = str(path)
        with pytest.raises(AssertionError, match="a context cannot be read"):
            check()


def test_a_filing_that_names_a_brand_or_another_segment_is_not_absent(tmp_path) -> None:
    entry, cik = _entry("OTEX"), "0001002638"
    assert_filer_absence_filed(entry, cik)
    for change, message in (
        ({"segment_members": []}, "the filing's segments are"),
        ({"dimensioned_facts": 95}, "the filing has 96 dimensioned facts"),
    ):
        with pytest.raises(AssertionError, match=message):
            assert_filer_absence_filed({**entry, "absent": {**entry["absent"], **change}}, cik)
    text = (FIXTURES / "otex_instance.xml").read_text()
    path = tmp_path / "brands.xml"
    path.write_text(text.replace("us-gaap:FiniteLivedIntangibleAssetsByMajorClassAxis", BRAND_AXIS))
    entry["instances"][0]["fixture"] = str(path)
    with pytest.raises(AssertionError, match="the filing names brands"):
        assert_filer_absence_filed(entry, cik)


def test_a_company_facts_fixture_without_the_filing_is_rejected() -> None:
    entry = _entry("CP")
    assert_fixture_has_filings(entry)
    entry["instances"][0]["accession"] = "0000016875-99-000001"
    with pytest.raises(AssertionError, match="has no facts from"):
        assert_fixture_has_filings(entry)


def test_an_accession_outside_a_fact_is_not_a_filing(tmp_path) -> None:
    entry = _entry("CP")
    assert_fixture_has_filings(entry)
    accession = entry["instances"][0]["accession"]
    text = (FIXTURES / entry["fixture"]).read_text()
    changed = text.replace(accession, "0000016875-99-000001")
    assert accession not in changed
    payload = json.loads(changed)
    payload["decoy"] = accession
    path = tmp_path / "decoy.json"
    path.write_text(json.dumps(payload))
    entry["fixture"] = str(path)
    with pytest.raises(AssertionError, match="has no facts from"):
        assert_fixture_has_filings(entry)


@requires_db
@pytest.mark.parametrize("ticker", ["OTEX", "SHOP", "CP"])
async def test_an_absence_fails_when_nothing_was_stored(db_session, ticker) -> None:
    entry = _entry(ticker)
    cik = await run_entry(db_session, {**entry, "instances": []})
    with pytest.raises(AssertionError, match="stored 0 of"):
        await assert_filer_absence_stored(db_session, cik, entry)


@requires_db
@pytest.mark.parametrize("ticker, count", [("OTEX", 96), ("SHOP", 36), ("CP", 52)])
async def test_an_absence_rejects_substituted_stored_facts(db_session, ticker, count) -> None:
    entry = _entry(ticker)
    cik = await run_entry(db_session, entry)
    assert_filer_absence_filed(entry, cik)
    await assert_filer_absence_stored(db_session, cik, entry)
    rows = (await db_session.execute(select(RawFact).where(
        RawFact.accession_number == entry["instances"][0]["accession"],
        RawFact.source == "inline_xbrl",
    ))).scalars().all()
    rows = [row for row in rows if row.dimensions]
    assert len(rows) == count
    row = rows[0]
    for field, wrong in {
        "taxonomy": "review", "concept": "NotTheFiledConcept", "unit": "JPY",
        "value": Decimal("-999999999999"), "period_start": date(1900, 1, 1),
        "period_end": date(1900, 1, 1), "dimensions": {"review:Axis": "review:Member"},
    }.items():
        original = getattr(row, field)
        assert original != wrong
        setattr(row, field, wrong)
        await db_session.flush()
        try:
            with pytest.raises(AssertionError, match="facts differ"):
                await assert_filer_absence_stored(db_session, cik, entry)
        finally:
            setattr(row, field, original)
            await db_session.flush()
    await assert_filer_absence_stored(db_session, cik, entry)


@requires_db
async def test_an_absence_rejects_duplicate_stored_facts(db_session) -> None:
    entry = _entry("OTEX")
    cik = await run_entry(db_session, entry)
    await assert_filer_absence_stored(db_session, cik, entry)
    rows = (await db_session.execute(select(RawFact).where(
        RawFact.accession_number == entry["instances"][0]["accession"],
        RawFact.source == "inline_xbrl",
    ))).scalars().all()
    rows = [row for row in rows if row.dimensions]
    assert len(rows) == 96
    row = rows[0]
    # A second row with identical semantic contents must not collapse in a set.
    duplicate = {column.name: getattr(row, column.name) for column in RawFact.__table__.columns
                 if column.name not in {"id", "fetched_at", "content_hash"}}
    assert row.content_hash != "f" * 64
    db_session.add(RawFact(**duplicate, content_hash="f" * 64))
    await db_session.flush()
    with pytest.raises(AssertionError, match="stored 97 of 96"):
        await assert_filer_absence_stored(db_session, cik, entry)


@requires_db
@pytest.mark.parametrize("ticker", ["OTEX", "SHOP", "CP"])
async def test_an_absent_filer_that_gains_a_row_is_rejected(db_session, ticker) -> None:
    entry = _entry(ticker)
    cik = await run_entry(db_session, entry)
    await assert_filer_absence_stored(db_session, cik, entry)
    wrong_kind = {**entry, "absent": {**entry["absent"], "segment_kind_reason": "not_reviewed"}}
    with pytest.raises(AssertionError, match="segment kind is"):
        await assert_filer_absence_stored(db_session, cik, wrong_kind)

    # An insufficient_data row, and an older year and version: any row counts.
    common = {"issuer_cik": cik, "fiscal_year": 2019, "mapping_version": "concepts_v1",
              "status": "insufficient_data", "reason": "x"}
    for row in (
        BrandFigure(**common, brand_key="b", figure="carrying_value", formula_version="v",
                    kind="named_brand", source_axis=BRAND_AXIS, caveats=[]),
        SegmentPayload(**common, axis=SEGMENT_AXIS, member_key="s", canonical_concept="segment_revenue"),
    ):
        db_session.add(row)
        await db_session.flush()
        with pytest.raises(AssertionError, match=f"1 rows now in {row.__tablename__}"):
            await assert_filer_absence_stored(db_session, cik, entry)
        await db_session.delete(row)
        await db_session.flush()


def test_the_format_rejects_anything_misspelled_missing_or_empty() -> None:
    good = load_entries()

    def broken(change, ticker="CPB"):
        entries = copy.deepcopy(good)
        (entry,) = [e for e in entries if e["ticker"] == ticker]
        change(entry)
        return entries

    def kettle(entry):
        return _figure(entry, "kettle", "impairment", 2025)

    cases = {
        "no dimensioned golden entries": [],
        "no instances": broken(lambda e: e.update(instances=[])),
        "no figures": broken(lambda e: e.update(figures=[])),
        "entry keys": broken(lambda e: e.update(note="x")),
        "instance keys": broken(lambda e: e["instances"][0].pop("fiscal_year")),
        "instance listed twice": broken(lambda e: e["instances"].append(e["instances"][0])),
        "figure keys": broken(lambda e: e["figures"][0].pop("unit")),
        "unknown store": broken(lambda e: e["figures"][0].update(store="canonical_facts")),
        "is not an instance": broken(lambda e: e["figures"][0].update(accession="x")),
        "figure listed twice": broken(lambda e: e["figures"].append(e["figures"][0])),
        "figure keys: .'value'": broken(lambda e: kettle(e).update(value=0)),
        "only a brand impairment": broken(lambda e: kettle(e).update(figure="carrying_value")),
        "unknown level": broken(lambda e: kettle(e).update(level="none")),
        "context leaves out": broken(lambda e: e["figures"][0].update(context={}), "QSR"),
        "entry keys: .'figures'": broken(lambda e: e.update(figures=[]), "OTEX"),
        "absent keys": broken(lambda e: e["absent"].pop("segment_members"), "OTEX"),
        "absence proved by no facts": broken(lambda e: e["absent"].update(dimensioned_facts=0), "OTEX"),
        "an absence reads one instance": broken(
            lambda e: e["instances"].append({**e["instances"][0], "accession": "x"}), "OTEX"),
    }
    for message, entries in cases.items():
        with pytest.raises(AssertionError, match=message):
            validate(entries)
    with pytest.raises(AssertionError, match="no dimensioned golden entries"):
        validate(None)
