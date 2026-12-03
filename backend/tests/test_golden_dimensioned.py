"""Golden figures that belong to one brand or segment (Story 13.6a, SM-1).

`test_golden_dataset.py` reads company facts, which carry no members. This reads the
`dimensioned:` list in the same YAML and runs the real pipeline over company facts
plus Inline XBRL instances.

Two independent checks per figure:
  1. the FILING: the instance, read with the standard library, holds that value for
     that member alone. An entry its fixture cannot reproduce asserts nothing.
  2. the STORE: the committed row and selected fields on its canonical member fact.
     The canonical fact's raw backlink is not audited here.
"""

from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BrandFigure, CanonicalMemberFact, SegmentPayload
from canonicalization.mappings import MAPPING_VERSION
from tests.conftest import requires_db

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
GOLDEN_FILE = TESTS / "golden" / "phase1_golden.yaml"

ENTRY_KEYS = {"ticker", "fixture", "instances", "figures"}
INSTANCE_KEYS = {"fixture", "accession", "fiscal_year"}
FIGURE_KEYS = {
    "store", "member_key", "figure", "fiscal_year", "period_end", "value", "unit",
    "accession", "axis", "member_as_filed", "filed_concept",
}
# store -> (table, member column, figure column, axis column)
STORES = {
    "brand_figures": (BrandFigure, "brand_key", "figure", "source_axis"),
    "segment_payloads": (SegmentPayload, "member_key", "canonical_concept", "axis"),
}
XBRLI = "{http://www.xbrl.org/2003/instance}"
EXPLICIT_MEMBER = "{http://xbrl.org/2006/xbrldi}explicitMember"


def validate(entries) -> list[dict]:
    """The entries, or an AssertionError. Nothing may be misspelled, missing or empty."""
    assert entries, "no dimensioned golden entries"
    for entry in entries:
        assert set(entry) == ENTRY_KEYS, f"entry keys: {sorted(set(entry) ^ ENTRY_KEYS)}"
        assert entry["instances"], f"{entry['ticker']}: no instances"
        assert entry["figures"], f"{entry['ticker']}: no figures"
        for instance in entry["instances"]:
            assert set(instance) == INSTANCE_KEYS, (
                f"instance keys: {sorted(set(instance) ^ INSTANCE_KEYS)}"
            )
        accessions = [i["accession"] for i in entry["instances"]]
        assert len(set(accessions)) == len(accessions), f"{entry['ticker']}: instance listed twice"
        seen = set()
        for figure in entry["figures"]:
            assert set(figure) == FIGURE_KEYS, f"figure keys: {sorted(set(figure) ^ FIGURE_KEYS)}"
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


def filed_values(path: Path, cik: str, figure: dict) -> set[tuple[Decimal, str]]:
    """(value, unit) of every fact for this concept, member ALONE, and period end."""
    prefixes: dict[str, str] = {}
    root = None
    for event, item in ElementTree.iterparse(path, events=("start-ns", "start")):
        if event == "start-ns":
            prefixes.setdefault(*item)
        elif root is None:
            root = item

    def local(element) -> str:
        return element.tag.rsplit("}", 1)[-1]

    contexts, units = set(), {}
    for element in root:
        if local(element) == "unit":
            measures = [m.text.strip() for m in element.iter() if local(m) == "measure"]
            units[element.get("id")] = "/".join(m.removeprefix("iso4217:") for m in measures)
        if element.tag != f"{XBRLI}context":
            continue
        containers = element.findall(f"{XBRLI}entity/{XBRLI}segment") + element.findall(f"{XBRLI}scenario")
        # A single recognized dimension does not prove the context is otherwise
        # unqualified. XBRL 2.1 also permits non-dimensional XML here. Fail closed
        # rather than repeating ingestion's assumption that it can be ignored.
        if any(_has_other_context_content(c) for c in containers):
            continue
        parts = list(element.iter())
        members = [
            (m.get("dimension"), (m.text or "").strip())
            for container in containers for m in container
        ]
        ends = [m.text.strip() for m in parts if local(m) in ("instant", "endDate")]
        ciks = [m.text.strip() for m in parts if local(m) == "identifier"]
        if (members, ends, ciks) == (
            [(figure["axis"], figure["member_as_filed"])], [figure["period_end"]], [cik],
        ):
            contexts.add(element.get("id"))

    prefix, name = figure["filed_concept"].split(":")
    tag = f"{{{prefixes[prefix]}}}{name}"
    return {
        (Decimal(fact.text), units[fact.get("unitRef")])
        for fact in root
        if fact.tag == tag and fact.get("contextRef") in contexts
    }


def _has_other_context_content(container: ElementTree.Element) -> bool:
    return bool((container.text or "").strip()) or any(
        m.tag != EXPLICIT_MEMBER or len(m) or (m.tail or "").strip()
        for m in container
    )


def assert_filed(entry: dict, cik: str, figure: dict) -> None:
    (instance,) = [i for i in entry["instances"] if i["accession"] == figure["accession"]]
    found = filed_values(FIXTURES / instance["fixture"], cik, figure)
    assert found == {(_amount(figure["value"]), figure["unit"])}, (
        f"{entry['ticker']} {figure['member_key']} FY{figure['fiscal_year']}: "
        f"the filing says {found or 'nothing'}"
    )


# --- check 2: what the pipeline stored ---------------------------------------


async def assert_stored(session: AsyncSession, cik: str, figure: dict) -> None:
    table, member_column, figure_column, axis_column = STORES[figure["store"]]
    label = f"{figure['store']} {figure['member_key']} {figure['figure']} FY{figure['fiscal_year']}"
    rows = (
        await session.execute(
            select(table).where(
                table.issuer_cik == cik,
                getattr(table, member_column) == figure["member_key"],
                getattr(table, figure_column) == figure["figure"],
                table.fiscal_year == figure["fiscal_year"],
                table.mapping_version == MAPPING_VERSION,
            )
        )
    ).scalars().all()
    assert len(rows) == 1, f"{label}: expected one row, found {len(rows)}"
    (row,) = rows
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
        "source dimensions": {figure["axis"]: figure["member_as_filed"]},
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
        cik = await run_entry(db_session, entry)
        # A second connection: only committed rows count.
        async with AsyncSession(bind=db_session.bind) as committed:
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


def test_the_format_rejects_anything_misspelled_missing_or_empty() -> None:
    good = load_entries()

    def broken(change):
        entries = copy.deepcopy(good)
        change(entries[0])
        return entries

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
    }
    for message, entries in cases.items():
        with pytest.raises(AssertionError, match=message):
            validate(entries)
    with pytest.raises(AssertionError, match="no dimensioned golden entries"):
        validate(None)
