"""Story 13.8b: `scripts/disposition_data_quality.py` writes only what the evidence supports.

The script runs against production, so every refusal is a real shape and each has a
positive control beside it. "Nothing written" is asserted on the rows' CONTENTS, not on a
count, because a count survives a substitution (2026-12-03 learning). Expected values
are literals.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models import CanonicalFact, DataQualityIssue, Filing, Issuer, IssueStatus, RawFact
from tests.conftest import requires_db

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "disposition_data_quality.py"
SPEC = Path(__file__).resolve().parents[1] / "data_quality" / "dispositions_v1.yaml"


def _module():
    spec = importlib.util.spec_from_file_location("disposition_data_quality", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(module)
    return module


mod = _module()
TODAY = date(2026, 12, 5)


# --- the precision rule, pure -------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "unit"),
    [
        ("5599864000", 1_000),  # SHOP revenue, to the thousand
        ("5600000000", 1_000_000),  # to the million: the cap, not 10^8
        ("4000000000", 1_000_000),  # trailing zeros past a million say nothing
        ("703500000", 100_000),  # CP, to the hundred thousand
        ("130821000", 1_000),
        ("50780", 10),
    ],
)
def test_the_unit_is_the_stated_precision_capped_at_a_million(value: str, unit: int) -> None:
    assert mod.unit_of(Decimal(value)) == unit


@pytest.mark.parametrize(
    ("values", "pair"),
    [
        (("5599864000", "5600000000"), True),  # SHOP revenue: 136k inside half a million
        (("703000000", "703500000"), True),  # CP capex: an exact tie counts
        (("-136448000", "-136000000"), True),  # negatives
        (("90520000", "93000000"), False),  # SHOP depreciation: 2.48M apart
        (("4455000000", "4456400000"), False),  # NVDA equity: a 1.4M recast, not rounding
        (("22341000000", "22346000000"), False),  # BCE PP&E: same precision, 5M apart
        (("50780", "50780000"), False),  # OTEX shares: a scale error
        (("4000000000", "4400000000"), False),  # would be a "pair" if 10^9 were a unit
        (("117000000", "117600000"), False),  # just over the tie
        (("5600000000",), False),
        (("5600000000", "5600000000"), False),
    ],
)
def test_a_precision_pair_is_one_figure_within_half_a_coarse_unit(values: tuple, pair: bool) -> None:
    assert mod.is_precision_pair(values) is pair


def test_the_shipped_spec_holds_15_reader_facing_dispositions() -> None:
    # 34 at 13.8b; Ops 32 removed SHOP's 19, which canonicalization now resolves itself.
    entries = mod.load_entries(SPEC)
    assert len(entries) == 15
    assert len({e.key for e in entries}) == 15
    by_ticker = {}
    for e in entries:
        by_ticker[e.ticker] = by_ticker.get(e.ticker, 0) + 1
    assert by_ticker == {"OTEX": 1, "BCE": 2, "CP": 9, "KO": 3}
    verdicts = sorted(e.verdict for e in entries)
    assert verdicts.count("resolved") == 1 and verdicts.count("accepted") == 14
    for e in entries:
        assert e.cause and e.evidence
        # The cause is rendered on the page: no story numbers or finding keys.
        assert "13.8b" not in e.cause and "_" not in e.cause


# --- DB fixtures --------------------------------------------------------------------


async def _issuer(session, cik: str, ticker: str) -> str:
    session.add(Issuer(cik=cik, ticker=ticker, name=f"Test {ticker}"))
    accn = f"{cik}-25-000001"
    session.add(Filing(accession_number=accn, issuer_cik=cik, form_type="10-K",
                       filing_date=date(2026, 2, 1), fiscal_year=2025, fiscal_year_end=date(2025, 12, 31)))
    await session.flush()
    return accn


async def _issue(session, accn: str, concept: str, fy: int, values: list[str], **detail) -> DataQualityIssue:
    status = detail.pop("status", IssueStatus.needs_review)
    issue = DataQualityIssue(
        accession_number=accn, issue_type="ambiguous_selection", status=status, raised_by="canonicalization",
        detail={"canonical_concept": concept, "fiscal_year": fy, "values": [f"{v}.000000" for v in values], **detail},
    )
    session.add(issue)
    await session.flush()
    return issue


async def _fact(session, cik: str, accn: str, concept: str, fy: int, value: str) -> None:
    session.add(CanonicalFact(issuer_cik=cik, accession_number=accn, canonical_concept=concept, fiscal_year=fy,
                              period_end=date(fy, 12, 31), value=Decimal(value), unit="USD",
                              mapping_version=mod.mapping_version()))
    await session.flush()


def _spec(tmp_path: Path, rows: dict) -> Path:
    path = tmp_path / "spec.yaml"
    path.write_text(json.dumps({"dispositions": rows}))  # JSON is YAML
    return path


def _entry(concept: str, fy: int, values: list[str], verdict: str, **extra) -> dict:
    return {"concept": concept, "fiscal_year": fy, "values": values, "verdict": verdict,
            "cause": f"cause of {concept}", "evidence": "test", **extra}


async def _snapshot(session) -> dict:
    """Every row's full contents, so 'nothing written' cannot pass on a count."""
    session.expire_all()
    rows = (await session.execute(select(DataQualityIssue))).scalars().all()
    return {str(r.id): (r.status, json.dumps(r.detail, sort_keys=True), r.updated_at) for r in rows}


async def _world(session):
    """OTEX: a fixed cause. SHOP: a precision pair whose year resolves, one whose year
    does not, and a genuine disagreement. AAPL: an open row on an issuer out of scope."""
    otex = await _issuer(session, "0001002638", "OTEX")
    shop = await _issuer(session, "0001594805", "SHOP")
    aapl = await _issuer(session, "0000320193", "AAPL")
    rows = {
        "fixed": await _issue(session, otex, "shares_outstanding", 2008, ["50780", "50780000"]),
        "pair_resolves": await _issue(session, shop, "receivables", 2022, ["273000000", "273055000"]),
        "pair_open": await _issue(session, shop, "revenue", 2022, ["5599864000", "5600000000"]),
        "genuine": await _issue(session, shop, "depreciation", 2022, ["90520000", "93000000"]),
        "other_issuer": await _issue(session, aapl, "revenue", 2008, ["32479000000", "37491000000"]),
    }
    await _fact(session, "0001002638", otex, "shares_outstanding", 2008, "50780000")
    await _fact(session, "0001594805", shop, "receivables", 2022, "273055000")
    spec = {
        "OTEX": [_entry("shares_outstanding", 2008, ["50780", "50780000"], "resolved", resolves_to="50780000")],
        "SHOP": [
            _entry("receivables", 2022, ["273000000", "273055000"], "dismissed"),
            _entry("revenue", 2022, ["5599864000", "5600000000"], "accepted"),
            _entry("depreciation", 2022, ["90520000", "93000000"], "accepted"),
        ],
    }
    return rows, spec


# --- apply ---------------------------------------------------------------------------


@requires_db
async def test_a_dry_run_plans_every_row_and_writes_nothing(db_session, tmp_path) -> None:
    _rows, spec = await _world(db_session)
    before = await _snapshot(db_session)
    plans = await mod.plan(db_session, mod.load_entries(_spec(tmp_path, spec)), TODAY)
    assert [(p.row.ticker, p.entry.concept, p.status) for p in plans] == [
        ("OTEX", "shares_outstanding", "resolved"),
        ("SHOP", "receivables", "dismissed"),
        ("SHOP", "revenue", "needs_review"),
        ("SHOP", "depreciation", "needs_review"),
    ]
    assert await _snapshot(db_session) == before


@requires_db
async def test_apply_writes_each_verdict_and_a_second_apply_changes_nothing(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    entries = mod.load_entries(_spec(tmp_path, spec))
    other_before = (rows["other_issuer"].status, json.dumps(rows["other_issuer"].detail, sort_keys=True))

    assert await mod.apply(db_session, await mod.plan(db_session, entries, TODAY), TODAY) == 4
    await db_session.flush()
    for issue in rows.values():
        await db_session.refresh(issue)

    assert rows["fixed"].status is IssueStatus.resolved
    assert rows["pair_resolves"].status is IssueStatus.dismissed
    # Accepted rows stay visible: needs_review is the status the page shows (AD-17).
    assert rows["pair_open"].status is IssueStatus.needs_review
    assert rows["genuine"].status is IssueStatus.needs_review
    assert rows["genuine"].detail == {
        "canonical_concept": "depreciation", "fiscal_year": 2022,
        "values": ["90520000.000000", "93000000.000000"],
        "resolution": "cause of depreciation",
        "disposition": {"verdict": "accepted", "story": "13.8b", "decided": "2026-12-05", "by": "dispositions_v1"},
    }
    assert (rows["other_issuer"].status, json.dumps(rows["other_issuer"].detail, sort_keys=True)) == other_before

    after_first = await _snapshot(db_session)
    second = await mod.plan(db_session, entries, TODAY)
    assert [p.changes for p in second] == [False, False, False, False]
    assert await mod.apply(db_session, second, TODAY) == 0
    assert await _snapshot(db_session) == after_first


# --- refusals: each writes nothing ----------------------------------------------------


async def _refuses(session, tmp_path, spec: dict, reason: str) -> None:
    before = await _snapshot(session)
    with pytest.raises(mod.Refusal, match=reason):
        await mod.plan(session, mod.load_entries(_spec(tmp_path, spec)), TODAY)
    assert await _snapshot(session) == before


@requires_db
async def test_an_open_row_with_no_entry_is_refused(db_session, tmp_path) -> None:
    _rows, spec = await _world(db_session)
    spec["SHOP"] = spec["SHOP"][:2]  # the genuine disagreement has no entry
    await _refuses(db_session, tmp_path, spec, "no entry for open row .*depreciation")


@requires_db
async def test_an_entry_matching_no_row_is_refused(db_session, tmp_path) -> None:
    _rows, spec = await _world(db_session)
    spec["SHOP"].append(_entry("cogs", 2022, ["2845745000", "2846000000"], "accepted"))
    await _refuses(db_session, tmp_path, spec, "cogs.*matches 0 rows")


@requires_db
async def test_an_entry_matching_two_rows_is_refused(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    await _issue(db_session, rows["genuine"].accession_number, "depreciation", 2022, ["90520000", "93000000"])
    await _refuses(db_session, tmp_path, spec, "depreciation.*matches 2 rows")


@requires_db
async def test_dismissing_a_real_disagreement_is_refused(db_session, tmp_path) -> None:
    _rows, spec = await _world(db_session)
    spec["SHOP"][2]["verdict"] = "dismissed"
    await _refuses(db_session, tmp_path, spec, "not one figure at two precisions")


@requires_db
async def test_dismissing_a_pair_whose_year_does_not_resolve_is_refused(db_session, tmp_path) -> None:
    _rows, spec = await _world(db_session)
    spec["SHOP"][1]["verdict"] = "dismissed"  # revenue: a precision pair, but no canonical row
    await _refuses(db_session, tmp_path, spec, "only explanation")


@requires_db
async def test_resolved_needs_the_current_mapping_to_give_its_value(db_session, tmp_path) -> None:
    _rows, spec = await _world(db_session)
    spec["OTEX"][0]["resolves_to"] = "50780"
    await _refuses(db_session, tmp_path, spec, "gives 50780000, not 50780")


@requires_db
async def test_someone_elses_resolution_is_never_overwritten(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    rows["genuine"].detail = {**rows["genuine"].detail, "resolution": "checked by hand"}
    await db_session.flush()
    await _refuses(db_session, tmp_path, spec, "someone else's resolution")


@requires_db
async def test_a_status_changed_after_this_spec_wrote_it_is_refused(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    entries = mod.load_entries(_spec(tmp_path, spec))
    await mod.apply(db_session, await mod.plan(db_session, entries, TODAY), TODAY)
    await db_session.flush()
    await db_session.refresh(rows["fixed"])
    rows["fixed"].status = IssueStatus.dismissed  # someone re-triaged it by hand
    await db_session.flush()
    await _refuses(db_session, tmp_path, spec, "status is dismissed, this spec set resolved")


# --- AC 7: the contamination evidence reads the stored source ------------------------


async def _raw(session, accn: str, value: int, dimensions) -> None:
    session.add(RawFact(accession_number=accn, taxonomy="us-gaap", concept="Revenues", unit="USD",
                        period_start=date(2017, 1, 1), period_end=date(2017, 12, 31), value=Decimal(value),
                        dimensions=dimensions, source="inline_xbrl", content_hash=f"h-{value}-{bool(dimensions)}"))
    await session.flush()


@requires_db
async def test_the_evidence_fails_on_a_dimensioned_source_and_passes_without_one(db_session, capsys) -> None:
    ko = await _issuer(db_session, "0000021344", "KO")
    await _issue(db_session, ko, "revenue", 2017, ["35410000000", "36212000000"])
    await _raw(db_session, ko, 35410000000, None)
    await _raw(db_session, ko, 36212000000, None)
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 0  # positive control

    await _raw(db_session, ko, 36212000000, {"srt:ProductOrServiceAxis": "member"})
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 1
    assert "FAIL KO FY2017 revenue 36212000000: Revenues" in capsys.readouterr().out


@requires_db
async def test_the_evidence_fails_when_a_value_has_no_source_at_all(db_session) -> None:
    ko = await _issuer(db_session, "0000021344", "KO")
    await _issue(db_session, ko, "revenue", 2017, ["35410000000", "36212000000"])
    await _raw(db_session, ko, 35410000000, None)
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 1


@requires_db
async def test_the_evidence_fails_when_it_reads_no_rows(db_session) -> None:
    await _issuer(db_session, "0000021344", "KO")
    assert await mod.evidence(db_session, date(2000, 1, 1)) == 1


# --- a disposition survives the nightly re-canonicalization --------------------------


@requires_db
async def test_a_dismissed_row_is_not_reraised_by_a_canonicalization_rerun(db_session) -> None:
    from canonicalization.canonicalize import canonicalize_issuer
    from canonicalization.mappings import seed_concept_mappings
    from ingestion.company_facts import parse_company_facts
    from raw_store.repository import persist_company_facts

    fixture = Path(__file__).parent / "fixtures" / "shop_company_facts.json"
    parsed = parse_company_facts(json.loads(fixture.read_text()))
    await persist_company_facts(db_session, parsed, ticker="SHOP")
    await seed_concept_mappings(db_session)
    db_session.add(RawFact(accession_number="0001594805-25-000010", taxonomy="us-gaap", concept="Assets",
                           unit="USD", period_end=date(2024, 12, 31), value=99999999999, source="inline_xbrl",
                           content_hash="conflict-13-8b", fetched_at=datetime(2020, 1, 1, tzinfo=timezone.utc)))
    await db_session.flush()
    await canonicalize_issuer(db_session, parsed.cik)
    await db_session.flush()
    flagged = (await db_session.execute(select(DataQualityIssue))).scalars().all()
    assert len(flagged) == 1, "the positive control: the conflict must be flagged"

    row = (await mod.load_rows(db_session))[0]
    entry = mod.Entry("SHOP", "ambiguous_selection", "total_assets", 2024, row.key[4], "dismissed", "cause", "e")
    await mod.apply(db_session, [mod.Plan(row, entry, "dismissed", "cause", None, False, True)], TODAY)
    await db_session.flush()

    # A new mapping version re-resolves every concept, reaching the flagging branch again.
    await canonicalize_issuer(db_session, parsed.cik, mapping_version="concepts_probe")
    await db_session.flush()
    db_session.expire_all()
    after = (await db_session.execute(select(DataQualityIssue))).scalars().all()
    assert [(a.status, a.detail["resolution"]) for a in after] == [(IssueStatus.dismissed, "cause")]
