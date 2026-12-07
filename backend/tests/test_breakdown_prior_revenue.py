"""A reported prior year stays available even when its revenue share is undefined."""
from decimal import Decimal

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import CanonicalFact
from tests.conftest import TEST_DB_URL, requires_db
from tests.test_citations_api import client as _client_fixture
from tests.test_fundamentals_breakdown import _breakdown, _facts

client = _client_fixture


@pytest.mark.parametrize("prior_revenue", ["0", "-100"])
def test_reported_nonpositive_prior_revenue_keeps_figures_and_valid_changes(prior_revenue):
    bd = _breakdown([
        *_facts(2025, revenue="1000", cogs="400", ebit="200", profit_before_tax="180", net_income="150"),
        *_facts(2024, revenue=prior_revenue, ebit="100", profit_before_tax="80", net_income="50"),
    ])
    assert bd.years == [2025, 2024]
    rows = {row.key: row for row in bd.rows}
    assert rows["revenue"].cells[1].value == Decimal(prior_revenue)
    for key in ("revenue", "ebit", "profit_before_tax", "earnings", "profit_before_tax_to_earnings"):
        cell = rows[key].cells[1]
        assert cell.value is not None
        assert cell.pct_of_revenue is None
        assert cell.reason == "share unavailable: revenue was zero or negative that year"
    assert rows["earnings"].cells[1].value == Decimal("50")
    assert rows["earnings"].change == "200.0"
    assert rows["revenue"].change is None
    assert rows["revenue"].change_reason == "last year was zero or negative"


@requires_db
@pytest.mark.parametrize("client", ["breakdown"], indirect=True)
async def test_http_breakdown_keeps_a_zero_revenue_prior_year(client):
    engine = create_async_engine(TEST_DB_URL)
    try:
        async with async_sessionmaker(engine)() as session:
            await session.execute(update(CanonicalFact).where(
                CanonicalFact.issuer_cik == "0000021344", CanonicalFact.fiscal_year == 2024,
                CanonicalFact.canonical_concept == "revenue",
            ).values(value=Decimal("0")))
            await session.commit()
        async with client as http:
            response = await http.get("/api/companies/KO/overview")
        assert response.status_code == 200
        bd = response.json()["fundamentals"]["breakdown"]
        assert bd["years"] == [2025, 2024]
        rows = {row["key"]: row for row in bd["rows"]}
        prior = rows["earnings"]["cells"][1]
        assert prior["value"] == 10631000000.0
        assert prior["pct_of_revenue"] is None
        assert prior["reason"] == "share unavailable: revenue was zero or negative that year"
        assert prior["figure"]["provenance"]["accession_number"] == "0000021344-25-000008"
        assert rows["earnings"]["change"] == "23.3"
    finally:
        await engine.dispose()
