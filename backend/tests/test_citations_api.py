"""Ops 18b: the citation map behind the citation card (#207).

Seeds rows directly so every expectation is a literal. Exercised through the real ASGI
app with the session dependency overridden, as test_changes_api.py does.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.deps import get_session
from app.main import app
from app.models import Base, CanonicalFact, Filing, Issuer, RawFact
from canonicalization.mappings.engine import MAPPING_VERSION
from fundamentals.engine import FUNDAMENTALS_RULE_OPERANDS, NON_COMPARABLE_COST_REASON, fundamentals_for_facts
from tests.conftest import TEST_DB_URL, requires_db

CIK = "0000021344"
OTHER_CIK = "0000718940"
ACC_2025 = "0001628280-26-010047"
ACC_2018 = "0000021344-19-000014"
ACC_OTHER = "0001193125-26-095004"
OLD = "concepts_v1"  # any version that is not MAPPING_VERSION


def _raw(acc: str, concept: str, value: str, taxonomy: str = "us-gaap") -> RawFact:
    return RawFact(
        id=uuid.uuid4(), accession_number=acc, taxonomy=taxonomy, concept=concept, unit="USD",
        value=Decimal(value), source="company_facts",
        content_hash=hashlib.sha256(f"{acc}{concept}{value}".encode()).hexdigest(),
    )


def _fact(acc: str, concept: str, fy: int, value: str, *, version: str = MAPPING_VERSION,
          raw: RawFact | None = None, derivation: str | None = None, superseded: bool = False,
          cik: str = CIK) -> CanonicalFact:
    return CanonicalFact(
        issuer_cik=cik, accession_number=acc, canonical_concept=concept, fiscal_year=fy,
        period_end=date(fy, 12, 31), value=Decimal(value), unit="USD", mapping_version=version,
        derivation=derivation, selected_from_raw_fact_id=raw.id if raw else None, superseded=superseded,
    )


async def _seed(s) -> None:
    s.add_all([
        Issuer(cik=CIK, ticker="KO", name="Coca-Cola"),
        Issuer(cik=OTHER_CIK, ticker="BCE", name="BCE"),
    ])
    await s.flush()
    s.add_all([
        Filing(accession_number=ACC_2025, issuer_cik=CIK, form_type="10-K", filing_date=date(2026, 2, 20),
               fiscal_year=2025, fiscal_year_end=date(2025, 12, 31),
               primary_document="ko-20251231.htm", is_inline_xbrl=True),
        # 18a's "not yet known" state: no document, no flag.
        Filing(accession_number=ACC_2018, issuer_cik=CIK, form_type="10-K", filing_date=date(2019, 2, 21),
               fiscal_year=2018, fiscal_year_end=date(2018, 12, 31)),
        Filing(accession_number=ACC_OTHER, issuer_cik=OTHER_CIK, form_type="40-F", filing_date=date(2026, 3, 6),
               fiscal_year=2025, fiscal_year_end=date(2025, 12, 31),
               primary_document="d86374d40f.htm", is_inline_xbrl=True),
    ])
    await s.flush()
    revenue = _raw(ACC_2025, "Revenues", "47941000000")
    cogs_old = _raw(ACC_2025, "CostOfRevenue", "18324000000")
    cogs_new = _raw(ACC_2025, "CostOfGoodsAndServicesSold", "18324000000")
    rev16_old = _raw(ACC_2018, "SalesRevenueNet", "41800000000")
    rev16_new = _raw(ACC_2018, "Revenues", "41863000000")
    other = _raw(ACC_OTHER, "Revenues", "1", taxonomy="ifrs-full")
    # Same tag, different value (an amendment's figure): restated by VALUE alone.
    ni_old = _raw(ACC_2025, "NetIncomeLoss", "13000000000")
    ni_new = _raw(ACC_2025, "NetIncomeLoss", "13108000000")
    s.add_all([revenue, cogs_old, cogs_new, rev16_old, rev16_new, other, ni_old, ni_new])
    await s.flush()
    s.add_all([
        # Filed, unchanged across versions: not restated.
        _fact(ACC_2025, "revenue", 2025, "47941000000", raw=revenue, version=OLD),
        _fact(ACC_2025, "revenue", 2025, "47941000000", raw=revenue),
        # Same value, different filed tag between versions: restated.
        _fact(ACC_2025, "cogs", 2025, "18324000000", raw=cogs_old, version=OLD),
        _fact(ACC_2025, "cogs", 2025, "18324000000", raw=cogs_new),
        # Derived in both versions, same value: no tag at all, so NOT restated.
        _fact(ACC_2025, "total_liabilities", 2025, "72647000000", derivation="assets_minus_equity", version=OLD),
        _fact(ACC_2025, "total_liabilities", 2025, "72647000000", derivation="assets_minus_equity"),
        # A superseded current-version row with a different value: excluded from the
        # facts, but it makes the key restated.
        _fact(ACC_2018, "revenue", 2016, "41800000000", raw=rev16_old, superseded=True),
        _fact(ACC_2018, "revenue", 2016, "41863000000", raw=rev16_new),
        _fact(ACC_2025, "net_income", 2025, "13000000000", raw=ni_old, version=OLD),
        _fact(ACC_2025, "net_income", 2025, "13108000000", raw=ni_new),
        # Only an OLD version: not a current fact, so not in the map.
        _fact(ACC_2018, "net_income", 2016, "6527000000", version=OLD),
        # Another issuer: never in KO's map, and never affects KO's restated set.
        _fact(ACC_OTHER, "revenue", 2025, "1", raw=other, cik=OTHER_CIK),
    ])
    await s.commit()


ACC_2024 = "0000021344-25-000008"


async def _seed_breakdown(s) -> None:
    """Ops 20: FY2025's ebit and profit before tax, and a whole FY2024 under its own
    filing, whose gross profit is derived (cogs only) so its citation must anchor
    on FY2024's revenue, not FY2025's."""
    s.add(Filing(accession_number=ACC_2024, issuer_cik=CIK, form_type="10-K", filing_date=date(2025, 2, 20),
                 fiscal_year=2024, fiscal_year_end=date(2024, 12, 31)))
    await s.flush()
    s.add_all([
        _fact(ACC_2025, "ebit", 2025, "13762000000"),
        _fact(ACC_2025, "profit_before_tax", 2025, "15998000000"),
        _fact(ACC_2024, "revenue", 2024, "47061000000"),
        _fact(ACC_2024, "cogs", 2024, "18324000000"),
        _fact(ACC_2024, "ebit", 2024, "9992000000"),
        _fact(ACC_2024, "profit_before_tax", 2024, "13086000000"),
        _fact(ACC_2024, "net_income", 2024, "10631000000"),
    ])
    await s.commit()


SU_CIK = "0000311337"
ACC_SU = "0001104659-26-020411"


async def _seed_flagged_cost(s) -> None:
    """Ops 41: Suncor FY2025's shape, through the REAL mapping flag. Its cost is
    `ifrs-full:CostOfInventoriesRecognisedAsExpenseDuringPeriod`, which
    `ifrs-full_v4.yaml` marks `like_for_like: false`; nothing in this test says so."""
    s.add(Issuer(cik=SU_CIK, ticker="SU", name="Suncor Energy"))
    await s.flush()
    s.add(Filing(accession_number=ACC_SU, issuer_cik=SU_CIK, form_type="40-F", filing_date=date(2026, 3, 1),
                 fiscal_year=2025, fiscal_year_end=date(2025, 12, 31)))
    await s.flush()
    revenue = _raw(ACC_SU, "Revenue", "52377000000", taxonomy="ifrs-full")
    cogs = _raw(ACC_SU, "CostOfInventoriesRecognisedAsExpenseDuringPeriod", "36100000000", taxonomy="ifrs-full")
    net_income = _raw(ACC_SU, "ProfitLoss", "5918000000", taxonomy="ifrs-full")
    s.add_all([revenue, cogs, net_income])
    await s.flush()
    s.add_all([
        _fact(ACC_SU, "revenue", 2025, "52377000000", raw=revenue, cik=SU_CIK),
        _fact(ACC_SU, "cogs", 2025, "36100000000", raw=cogs, cik=SU_CIK),
        _fact(ACC_SU, "net_income", 2025, "5918000000", raw=net_income, cik=SU_CIK),
    ])
    await s.commit()


@pytest_asyncio.fixture
async def client(request):
    engine = create_async_engine(TEST_DB_URL)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with sm() as s:
        await _seed(s)
        precision_value = getattr(request, "param", None)
        if precision_value == "breakdown":
            await _seed_breakdown(s)
        elif precision_value == "flagged_cost":
            await _seed_flagged_cost(s)
        elif precision_value is not None:
            # A current fact that is also a canonical derivation's operand.
            assets = _raw(ACC_2025, "Assets", precision_value)
            s.add(assets)
            await s.flush()
            s.add(_fact(ACC_2025, "total_assets", 2025, precision_value, raw=assets))
            await s.commit()

    async def _override():
        async with sm() as s:
            yield s

    app.dependency_overrides[get_session] = _override
    yield AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@requires_db
async def test_citation_map_entries_are_literal(client) -> None:
    async with client as c:
        r = await c.get("/api/companies/ko/citations")
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "ok"
    assert (body["ticker"], body["cik"], body["mapping_version"]) == ("KO", CIK, MAPPING_VERSION)
    assert body["facts"] == [
        {"canonical_concept": "cogs", "fiscal_year": 2025, "accession_number": ACC_2025,
         "value": "18324000000.000000", "unit": "USD", "derivation": None,
         "source_tag": "us-gaap:CostOfGoodsAndServicesSold", "restated": True},
        {"canonical_concept": "net_income", "fiscal_year": 2025, "accession_number": ACC_2025,
         "value": "13108000000.000000", "unit": "USD", "derivation": None,
         "source_tag": "us-gaap:NetIncomeLoss", "restated": True},
        {"canonical_concept": "revenue", "fiscal_year": 2016, "accession_number": ACC_2018,
         "value": "41863000000.000000", "unit": "USD", "derivation": None,
         "source_tag": "us-gaap:Revenues", "restated": True},
        {"canonical_concept": "revenue", "fiscal_year": 2025, "accession_number": ACC_2025,
         "value": "47941000000.000000", "unit": "USD", "derivation": None,
         "source_tag": "us-gaap:Revenues", "restated": False},
        {"canonical_concept": "total_liabilities", "fiscal_year": 2025, "accession_number": ACC_2025,
         "value": "72647000000.000000", "unit": "USD", "derivation": "assets_minus_equity",
         "source_tag": None, "restated": False},
    ]
    # Each cited filing once; the other issuer's filing never appears.
    assert body["filings"] == {
        ACC_2025: {"form_type": "10-K", "filing_date": "2026-02-20", "fiscal_year": 2025,
                   "fiscal_year_end": "2025-12-31", "primary_document": "ko-20251231.htm",
                   "is_inline_xbrl": True},
        ACC_2018: {"form_type": "10-K", "filing_date": "2019-02-21", "fiscal_year": 2018,
                   "fiscal_year_end": "2018-12-31", "primary_document": None, "is_inline_xbrl": None},
    }


@requires_db
async def test_ifrs_filing_keeps_its_taxonomy_and_form(client) -> None:
    async with client as c:
        r = await c.get("/api/companies/BCE/citations")
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "ok"
    assert (body["ticker"], body["cik"], body["mapping_version"]) == ("BCE", OTHER_CIK, MAPPING_VERSION)
    assert body["facts"] == [
        {"canonical_concept": "revenue", "fiscal_year": 2025, "accession_number": ACC_OTHER,
         "value": "1.000000", "unit": "USD", "derivation": None,
         "source_tag": "ifrs-full:Revenues", "restated": False},
    ]
    assert body["filings"] == {
        ACC_OTHER: {"form_type": "40-F", "filing_date": "2026-03-06", "fiscal_year": 2025,
                    "fiscal_year_end": "2025-12-31", "primary_document": "d86374d40f.htm",
                    "is_inline_xbrl": True},
    }


@requires_db
@pytest.mark.parametrize(("client", "expected"), [
    ("47941000000.123456", "47941000000.123456"),
    ("9007199254740993.000000", "9007199254740993.000000"),
], indirect=["client"])
async def test_citation_operand_keeps_every_stored_decimal_digit(client, expected) -> None:
    async with client as c:
        r = await c.get("/api/companies/KO/citations")
    assert r.status_code == 200
    operand = next(f for f in r.json()["facts"] if f["canonical_concept"] == "total_assets")
    assert operand == {
        "canonical_concept": "total_assets", "fiscal_year": 2025, "accession_number": ACC_2025,
        "value": expected, "unit": "USD", "derivation": None,
        "source_tag": "us-gaap:Assets", "restated": False,
    }


@requires_db
async def test_rules_carry_each_declared_operand_list(client) -> None:
    async with client as c:
        rules = (await c.get("/api/companies/KO/citations")).json()["rules"]
    assert rules["assets_minus_equity"] == {"operation": "subtract", "operands": ["total_assets", "stockholders_equity"]}
    assert rules["cash_plus_cash_equivalents"]["operation"] == "add"
    assert rules["fundamentals_v1.gross_profit_from_revenue_minus_cogs"] == {
        "operation": "subtract", "operands": ["revenue", "cogs"]}
    assert rules["fundamentals_v1.other_from_gross_profit_minus_earnings"] == {
        "operation": "subtract", "operands": ["gross_profit", "net_income"]}
    assert rules["fundamentals_v1.other_from_revenue_minus_earnings"] == {
        "operation": "subtract", "operands": ["revenue", "net_income"]}


@requires_db
async def test_unknown_ticker_is_not_available(client) -> None:
    async with client as c:
        r = await c.get("/api/companies/NOPE/citations")
    assert r.status_code == 200
    assert r.json() == {"state": "not_available", "ticker": "NOPE", "message": "Company not yet covered."}


def _facts(**values):
    return [SimpleNamespace(canonical_concept=k, fiscal_year=2025, value=Decimal(v)) for k, v in values.items()]


def test_fundamentals_rule_operands_match_the_arithmetic() -> None:
    """The declared operands are the ones the engine subtracts (Ops 18b)."""
    with_cost = fundamentals_for_facts(_facts(revenue="100", cogs="30", net_income="20"))
    without_cost = fundamentals_for_facts(_facts(revenue="100", net_income="20"))
    seen = {}
    for result, values in ((with_cost, {"revenue": 100, "cogs": 30, "gross_profit": 70, "net_income": 20}),
                           (without_cost, {"revenue": 100, "net_income": 20})):
        for bar in result.waterfall:
            rule = bar.figure.derivation
            if rule:
                first, second = FUNDAMENTALS_RULE_OPERANDS[rule]
                assert bar.figure.value == values[first] - values[second], rule
                seen[rule] = bar.figure.value
    assert seen == {
        "fundamentals_v1.gross_profit_from_revenue_minus_cogs": 70,
        "fundamentals_v1.other_from_gross_profit_minus_earnings": 50,
        "fundamentals_v1.other_from_revenue_minus_earnings": 80,
    }


@requires_db
async def test_overview_serves_per_dollar_cents_citing_what_the_waterfall_cites(client) -> None:
    """Ops 19 (#204). The seed's current KO FY2025 facts: revenue 47,941M, cogs
    18,324M, net income 13,108M, so derived other = 16,509M. Shares 38.222 /
    34.436 / 27.342: half-up gives 38.2 / 34.4 / 27.3 = 99.9, and the largest
    remainder (.0419) moves earnings to 27.4."""
    async with client as c:
        r = await c.get("/api/companies/KO/overview")
    assert r.status_code == 200
    fundamentals = r.json()["fundamentals"]
    pd = fundamentals["per_dollar"]
    assert [(p["stage"], p["cents"]) for p in pd["parts"]] == [
        ("cost_of_revenue", "38.2"),
        ("other", "34.4"),
        ("earnings", "27.4"),
    ]
    assert pd["bar"] is True
    assert pd["bar_reason"] is None
    # Pin the payload to the seeded facts, independently of the waterfall:
    # comparing two fields from the same response misses a shared serializer bug.
    expected_earnings = {
        "value": 13108000000.0,
        "provenance": {
            "accession_number": "0001628280-26-010047",
            "canonical_concept": "net_income",
            "fiscal_year": 2025,
            "period_end": "2025-12-31",
            "source_filing_form": None,
            "derivation": None,
            "member": None,
        },
        "reason": None,
        "as_of": None,
        "source": None,
    }
    assert pd["parts"] == [
        {
            "stage": "cost_of_revenue",
            "cents": "38.2",
            "figure": {
                "value": 18324000000.0,
                "provenance": {
                    "accession_number": "0001628280-26-010047",
                    "canonical_concept": "cogs",
                    "fiscal_year": 2025,
                    "period_end": "2025-12-31",
                    "source_filing_form": None,
                    "derivation": None,
                    "member": None,
                },
                "reason": None,
                "as_of": None,
                "source": None,
            },
        },
        {
            "stage": "other",
            "cents": "34.4",
            "figure": {
                "value": 16509000000.0,
                "provenance": {
                    "accession_number": "0001628280-26-010047",
                    "canonical_concept": "other",
                    "fiscal_year": 2025,
                    "period_end": "2025-12-31",
                    "source_filing_form": None,
                    "derivation": "fundamentals_v1.other_from_gross_profit_minus_earnings",
                    "member": None,
                },
                "reason": None,
                "as_of": None,
                "source": None,
            },
        },
        {"stage": "earnings", "cents": "27.4", "figure": expected_earnings},
    ]
    assert fundamentals["revenue"] == {
        "value": 47941000000.0,
        "provenance": {
            "accession_number": "0001628280-26-010047",
            "canonical_concept": "revenue",
            "fiscal_year": 2025,
            "period_end": "2025-12-31",
            "source_filing_form": None,
            "derivation": None,
            "member": None,
        },
        "reason": None,
        "as_of": None,
        "source": None,
    }
    assert fundamentals["earnings"] == expected_earnings
    waterfall = {bar["stage"]: bar["figure"] for bar in fundamentals["waterfall"]}
    for part in pd["parts"]:
        assert part["figure"] == waterfall[part["stage"]]
    assert pd["parts"][1]["figure"]["provenance"]["derivation"] == (
        "fundamentals_v1.other_from_gross_profit_minus_earnings"
    )


@requires_db
@pytest.mark.parametrize("client", ["breakdown"], indirect=True)
async def test_overview_serves_the_breakdown_citing_each_years_own_facts(client) -> None:
    """Ops 20 (#205). FY2025 is the base seed (gross profit derived: 47,941M -
    18,324M = 29,617M) plus filed ebit and profit before tax; FY2024 is
    _seed_breakdown's. Every figure below is worked by hand."""
    async with client as c:
        r = await c.get("/api/companies/KO/overview")
    assert r.status_code == 200
    fundamentals = r.json()["fundamentals"]
    bd = fundamentals["breakdown"]
    assert bd["years"] == [2025, 2024]
    assert bd["ebit_derived"] is False
    assert [
        (row["kind"], row["key"], [(c["value"], c["pct_of_revenue"]) for c in row["cells"]], row["change"])
        for row in bd["rows"]
    ] == [
        ("total", "revenue", [(47941000000.0, "100.0"), (47061000000.0, "100.0")], "1.9"),
        ("step", "revenue_to_gross_profit", [(-18324000000.0, "-38.2"), (-18324000000.0, "-38.9")], None),
        ("total", "gross_profit", [(29617000000.0, "61.8"), (28737000000.0, "61.1")], "3.1"),
        ("step", "gross_profit_to_ebit", [(-15855000000.0, "-33.1"), (-18745000000.0, "-39.8")], None),
        ("total", "ebit", [(13762000000.0, "28.7"), (9992000000.0, "21.2")], "37.7"),
        ("step", "ebit_to_profit_before_tax", [(2236000000.0, "4.7"), (3094000000.0, "6.6")], None),
        ("total", "profit_before_tax", [(15998000000.0, "33.4"), (13086000000.0, "27.8")], "22.3"),
        ("step", "profit_before_tax_to_earnings", [(-2890000000.0, "-6.0"), (-2455000000.0, "-5.2")], None),
        ("total", "earnings", [(13108000000.0, "27.3"), (10631000000.0, "22.6")], "23.3"),
    ]
    rows = {row["key"]: row for row in bd["rows"]}
    # Steps carry no citation; totals carry one per year.
    assert all(c["figure"] is None for row in bd["rows"] if row["kind"] == "step" for c in row["cells"])
    # D-20-6: the latest year's shared totals are Ops 19's serialized figures.
    waterfall = {bar["stage"]: bar["figure"] for bar in fundamentals["waterfall"]}
    assert rows["revenue"]["cells"][0]["figure"] == fundamentals["revenue"]
    assert rows["earnings"]["cells"][0]["figure"] == fundamentals["earnings"]
    assert rows["gross_profit"]["cells"][0]["figure"] == waterfall["gross_profit"]
    # Last year's DERIVED gross profit cites last year's filing, not this year's.
    assert rows["gross_profit"]["cells"][1]["figure"]["provenance"] == {
        "accession_number": ACC_2024,
        "canonical_concept": "gross_profit",
        "fiscal_year": 2024,
        "period_end": "2024-12-31",
        "source_filing_form": None,
        "derivation": "fundamentals_v1.gross_profit_from_revenue_minus_cogs",
        "member": None,
    }
    assert rows["ebit"]["cells"][1]["figure"]["provenance"]["accession_number"] == ACC_2024
    assert rows["ebit"]["cells"][0]["figure"]["provenance"]["canonical_concept"] == "ebit"


@requires_db
@pytest.mark.parametrize("client", ["flagged_cost"], indirect=True)
async def test_overview_withholds_a_cost_the_mapping_flags(client) -> None:
    """Ops 41 (#246), end to end: the overview resolves the flag from the cost's
    source tag, so neither cost nor gross profit is served and the per-dollar card
    is other 46,459M (88.7) + earnings 5,918M (11.3). Before: 16,277M gross profit
    and 68.9 cents of cost."""
    async with client as c:
        r = await c.get("/api/companies/SU/overview")
    assert r.status_code == 200
    fundamentals = r.json()["fundamentals"]
    waterfall = {bar["stage"]: bar["figure"] for bar in fundamentals["waterfall"]}
    for stage in ("cost_of_revenue", "gross_profit"):
        assert waterfall[stage]["value"] is None
        assert waterfall[stage]["reason"] == NON_COMPARABLE_COST_REASON
    assert waterfall["other"]["value"] == 46459000000.0
    pd = fundamentals["per_dollar"]
    assert [(p["stage"], p["cents"]) for p in pd["parts"]] == [("other", "88.7"), ("earnings", "11.3")]

    rows = {row["key"]: row for row in fundamentals["breakdown"]["rows"]}
    assert rows["gross_profit"]["kind"] == "absent"
    assert rows["gross_profit"]["cells"][0]["reason"] == NON_COMPARABLE_COST_REASON
    assert "revenue_to_gross_profit" not in rows
