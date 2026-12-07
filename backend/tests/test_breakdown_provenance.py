"""Ops 20: overview figures retain canonical derivations without a citation map."""

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import CanonicalFact
from canonicalization.mappings.engine import MAPPING_VERSION
from tests.conftest import TEST_DB_URL, requires_db
from tests.test_citations_api import ACC_2024, ACC_2025, CIK, _fact
from tests.test_citations_api import client as citation_client

client = citation_client


@requires_db
@pytest.mark.parametrize("client", ["breakdown"], indirect=True)
async def test_overview_retains_canonical_derivations_for_both_breakdown_years(client) -> None:
    # The shared API fixture creates only the guarded TEST_DB_URL database. Add
    # stored derived totals, rather than letting fundamentals_v1 rebuild them.
    engine = create_async_engine(TEST_DB_URL)
    try:
        async with async_sessionmaker(engine)() as session:
            await session.execute(
                update(CanonicalFact)
                .where(
                    CanonicalFact.issuer_cik == CIK,
                    CanonicalFact.mapping_version == MAPPING_VERSION,
                    CanonicalFact.canonical_concept == "ebit",
                )
                .values(derivation="ebit_pbt_plus_interest")
            )
            session.add_all([
                _fact(ACC_2025, "gross_profit", 2025, "29617000000", derivation="revenue_minus_cost_of_sales"),
                _fact(ACC_2024, "gross_profit", 2024, "28737000000", derivation="revenue_minus_cost_of_sales"),
            ])
            await session.commit()
    finally:
        await engine.dispose()

    async with client as connection:
        response = await connection.get("/api/companies/KO/overview")
    assert response.status_code == 200
    fundamentals = response.json()["fundamentals"]
    breakdown = fundamentals["breakdown"]
    assert breakdown["years"] == [2025, 2024]
    assert breakdown["ebit_derived"] is True
    rows = {row["key"]: row for row in breakdown["rows"]}

    for concept, values, rule in (
        ("gross_profit", [29617000000.0, 28737000000.0], "revenue_minus_cost_of_sales"),
        ("ebit", [13762000000.0, 9992000000.0], "ebit_pbt_plus_interest"),
    ):
        assert [cell["value"] for cell in rows[concept]["cells"]] == values
        assert [cell["figure"]["provenance"] for cell in rows[concept]["cells"]] == [
            {
                "accession_number": accession,
                "canonical_concept": concept,
                "fiscal_year": year,
                "period_end": period_end,
                "source_filing_form": None,
                "derivation": rule,
                "member": None,
            }
            for accession, year, period_end in (
                (ACC_2025, 2025, "2025-12-31"),
                (ACC_2024, 2024, "2024-12-31"),
            )
        ]

    # Shared latest-year figures must agree with the existing waterfall surface.
    gross_profit_bar = next(bar for bar in fundamentals["waterfall"] if bar["stage"] == "gross_profit")
    assert rows["gross_profit"]["cells"][0]["figure"] == gross_profit_bar["figure"]
    assert rows["revenue"]["cells"][0]["figure"]["provenance"]["derivation"] is None
