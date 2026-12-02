"""Epic 3 — Verdict (3.1), Methodology (3.4), Explanation (3.5/3.6)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from api.deps import get_session
from api.schemas import LensScoreOut, SignalOut
from app.config import Settings
from app.main import app
from app.models import Base
from canonicalization.canonicalize import canonicalize_issuer
from canonicalization.mappings import seed_concept_mappings
from explanation.llm import polish, rewrite_enabled
from explanation.score_format import band_edges, format_score
from explanation.template import _lens_sentences
from ingestion.company_facts import parse_company_facts
from raw_store.market_prices import upsert_fye_close
from raw_store.repository import persist_company_facts
from scoring.runner import score_altman, score_beneish, score_piotroski, score_sloan
from tests.conftest import TEST_DB_URL, requires_db

FIXTURE = Path(__file__).parent / "fixtures" / "shop_company_facts.json"


@pytest_asyncio.fixture
async def seeded_app():
    engine = create_async_engine(TEST_DB_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with sm() as session:
        parsed = parse_company_facts(json.loads(FIXTURE.read_text()))
        await persist_company_facts(session, parsed, ticker="SHOP")
        await seed_concept_mappings(session)
        await canonicalize_issuer(session, parsed.cik)
        await upsert_fye_close(session, issuer_cik=parsed.cik, price_date=date(2024, 12, 31), close_price=106.20)
        await score_piotroski(session, parsed.cik, 2024)
        await score_sloan(session, parsed.cik, 2024)
        await score_beneish(session, parsed.cik, 2024)
        await score_altman(session, parsed.cik, 2024)
        await session.commit()

    async def _override():
        async with sm() as s:
            yield s

    app.dependency_overrides[get_session] = _override
    yield app
    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@requires_db
async def test_verdict_juxtaposes_four_models_with_phase_honesty(seeded_app) -> None:
    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        body = (await client.get("/api/companies/SHOP/overview")).json()
    verdict_models = {v["model"] for v in body["verdict"]}
    assert verdict_models == {"piotroski", "altman", "beneish", "sloan"}
    # No blended single number: each item carries its own band, not a combined score.
    assert all("band_label" in v for v in body["verdict"])
    # Phase honesty: Value + Growth shown as pending (FR-9).
    assert body["lenses_pending"] == ["value", "growth"]


@requires_db
async def test_every_score_carries_the_one_display_string(seeded_app) -> None:
    """Ops 11 (score_display_has_two_formatters): the overview ships the formatted
    score, the verdict copies its lens's string, and the explanation sentence prints
    that same string. One formatter, so the headline and sentence cannot disagree."""
    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        body = (await client.get("/api/companies/SHOP/overview")).json()
        explanations = (await client.get("/api/companies/SHOP/explanation")).json()["explanations"]

    computed = [s for s in body["scores"] if s["aggregate_value"] is not None]
    assert computed, "the fixture must exercise at least one computed score"
    for s in body["scores"]:
        if s["aggregate_value"] is None:
            assert s["display_value"] is None
            continue
        edges = band_edges(s["formula_version"])
        assert s["display_value"] == format_score(s["model"], Decimal(str(s["aggregate_value"])), edges)

    by_year = {(s["model"], s["fiscal_year"]): s["display_value"] for s in body["scores"]}
    for v in body["verdict"]:
        assert v["display_value"] == by_year[(v["model"], v["fiscal_year"])]

    for e in explanations:
        shown = by_year.get((e["model"], e["fiscal_year"]))
        if shown is not None:
            assert f" is {shown}" in e["text"], e["text"]


@requires_db
async def test_methodology_reads_versioned_spec(seeded_app) -> None:
    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        body = (await client.get("/api/methodology/piotroski")).json()
    assert body["state"] == "ok"
    assert body["formula_version"] == "piotroski_v1"
    assert "net_income" in body["inputs"]
    assert "Piotroski" in body["source"]

    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        missing = (await client.get("/api/methodology/nope")).json()
    assert missing["state"] == "not_available"


@requires_db
async def test_methodology_route_serves_the_derivation_decisions(seeded_app) -> None:
    """The page renders what the ROUTE returns, so the contract is checked here and
    not only at the function that builds it (D8 consequence 3)."""
    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        body = (await client.get("/api/methodology/altman")).json()

    ebit = next(d for d in body["derivations"] if d["concept"] == "ebit")
    assert ebit["kind"] == "decision"
    assert ebit["expression"] == "profit_before_tax + interest_expense"
    assert ebit["rationale"]


@requires_db
async def test_explanation_is_cited_and_deterministic(seeded_app) -> None:
    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        body = (await client.get("/api/companies/SHOP/explanation")).json()
    assert body["state"] == "ok"
    assert body["llm_rewrite"] is False  # no key configured in tests
    piotroski = next(e for e in body["explanations"] if e["model"] == "piotroski")
    assert "Piotroski F-Score" in piotroski["text"]
    assert piotroski["citations"]  # grounded in provenance (accession numbers)


@requires_db
async def test_explanation_read_never_calls_the_llm(seeded_app, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ops 6a: a public read cannot spend LLM credits, even with a key set and
    `polish_text=true`. The read used to make one call per explanation."""
    import explanation.llm as llm

    calls: list[str] = []

    async def _fake_call(text: str, model: str) -> str:
        calls.append(text)
        return "POLISHED"

    # The live seam `polish()` resolves at call time, so this catches a call made
    # through any import of `polish`, not only through one module's binding.
    monkeypatch.setattr(llm, "_call_anthropic", _fake_call)
    monkeypatch.setenv("LLM_API_KEY", "test-key-not-real")
    assert llm.rewrite_enabled() is True  # positive control: the paid path is armed

    async with AsyncClient(transport=ASGITransport(app=seeded_app), base_url="http://test") as client:
        polished = await client.get("/api/companies/SHOP/explanation", params={"polish_text": "true"})
        plain = (await client.get("/api/companies/SHOP/explanation")).json()

    assert polished.status_code == 200  # the flag is still accepted
    body = polished.json()
    assert len(body["explanations"]) > 0  # assert on rows that exist, not an empty list
    assert calls == []
    assert body["llm_rewrite"] is False
    assert body["explanations"] == plain["explanations"]  # deterministic text, unchanged
    components = [e for e in body["explanations"] if e["model"] in ("altman", "beneish")]
    assert len(components) == 2
    for explanation in components:
        assert explanation["citations"]
        assert len(explanation["citations"]) == len(set(explanation["citations"]))
        assert "106.20 USD" not in explanation["text"]


async def test_llm_rewrite_disabled_returns_text_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    # No LLM key -> rewrite is a safe no-op (deterministic-only, AD-7).
    #
    # Pin that precondition rather than inheriting it from the ambient environment.
    # `rewrite_enabled()` reads Settings, which resolves LLM_API_KEY from BOTH the
    # process env and an `.env` file (`env_file` in Settings.model_config, resolved
    # relative to the CWD). CI sets neither, so this passed there while failing for
    # anyone who had sourced a real `.env` — green CI wrongly implying the test was
    # sound. Clearing both inputs makes the result independent of who runs it and
    # from where. Mirrors test_health.py's `delenv` + `_env_file=None` approach;
    # `model_config` is a plain dict, so monkeypatch reverts it after the test.
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)

    assert rewrite_enabled() is False
    original = "Piotroski F-Score for FY2024 is 7 — classified Strong."
    assert await polish(original) == original


@pytest.mark.parametrize(("model", "key", "aggregate", "display", "band", "expected"), [
    ("altman", "x3_ebit", 4.216667, "4.22", "Safe",
     "Altman Z-Score for FY2024 is 4.22 — classified Safe. Components computed: EBIT."),
    ("beneish", "tata", -2.635965, "-2.64", "No manipulation flag",
     "Beneish M-Score for FY2024 is -2.64 — classified No manipulation flag. Components computed: Total Accruals."),
])
def test_new_component_provenance_adds_citations_without_adding_explanation_figures(
    model, key, aggregate, display, band, expected,
) -> None:
    signal = SignalOut(
        signal_key=key, status="pass", value=1234567.123456, band_label=None,
        input_display="2345678.1234", weight_display="3456789.1", contribution_display="4567890.1234",
        provenance=[], market_sources=[{
            "kind": "market_price", "source": "tiingo", "date": "2024-12-31",
            "value_display": "9876543.21 USD",
        }],
    )
    lens = LensScoreOut(model=model, category="quality_health", fiscal_year=2024,
                       formula_version=f"{model}_v1", aggregate_value=aggregate,
                       display_value=display, band_label=band, applicability="computed", signals=[signal])
    assert _lens_sentences(lens) == (expected, [])
    cited = SignalOut(**{**signal.model_dump(), "provenance": [
        {"accession_number": "0000000000-25-000001", "canonical_concept": "net_income",
         "fiscal_year": 2024, "period_end": "2024-12-31"},
        {"accession_number": "0000000000-25-000001", "canonical_concept": "total_assets",
         "fiscal_year": 2024, "period_end": "2024-12-31"},
        {"accession_number": "0000000000-25-000002", "canonical_concept": "cash_from_operations",
         "fiscal_year": 2024, "period_end": "2024-12-31"},
    ]})
    lens.signals = [cited]
    assert _lens_sentences(lens) == (expected, ["0000000000-25-000001", "0000000000-25-000002"])
