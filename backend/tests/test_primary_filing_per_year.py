"""Ops 35: one primary annual filing per fiscal year, keyed the way canonical facts are.

A canonical fact's `fiscal_year` is its `period_end.year`. The picker keyed filings by
EDGAR's `fy` label instead, which is wrong on some filings (NVDA's 10-Ks filed
2011-2014 carry a label one year early). NVDA's FY2010 and FY2011 10-Ks both carried
label 2010, so only one survived, and FY2011 never had a year-end price fetched: its
Altman value is missing on production.
"""

from __future__ import annotations

from datetime import date

from app.models import Filing
from ingestion.company_facts import ParsedFiling
import pytest

from pipeline.run import _primary_filing_per_year, select_entries
from pipeline.universe import PHASE1_UNIVERSE


def _parsed(accession: str, form: str, edgar_fy: int, year_end: str) -> ParsedFiling:
    return ParsedFiling(
        accession_number=accession, form_type=form, filing_date="2011-03-16",
        fiscal_year=edgar_fy, fiscal_year_end=year_end,
    )


def test_two_filings_sharing_an_edgar_label_each_keep_their_own_year() -> None:
    fy2010 = _parsed("0001045810-10-000012", "10-K", 2010, "2010-01-31")
    fy2011 = _parsed("0001045810-11-000015", "10-K", 2010, "2011-01-30")  # label one year early

    picked = _primary_filing_per_year({f.accession_number: f for f in (fy2010, fy2011)})

    assert {y: f.accession_number for y, f in picked.items()} == {
        2010: "0001045810-10-000012",
        2011: "0001045810-11-000015",
    }


def test_stored_filings_with_date_year_ends_are_keyed_the_same_way() -> None:
    fy2023 = Filing(
        accession_number="0001594805-24-000007", issuer_cik="0001594805", form_type="40-F",
        filing_date=date(2024, 2, 13), fiscal_year=2022, fiscal_year_end=date(2023, 12, 31),
    )

    assert {y: f.accession_number for y, f in _primary_filing_per_year([fy2023]).items()} == {
        2023: "0001594805-24-000007"
    }


def test_the_original_still_wins_over_an_amendment_of_its_year() -> None:
    """A narrow amendment's own year end is unreliable (CP's 10-K/As are dated to
    their filing date), so the original keeps the year whichever arrives first. The
    amendment here is dated like CP's, so keying by year end must not split them."""
    original = _parsed("0000016875-21-000010", "40-F", 2020, "2020-12-31")
    amendment = _parsed("0000016875-21-000020", "40-F/A", 2020, "2021-03-15")

    for order in ([original, amendment], [amendment, original]):
        picked = _primary_filing_per_year(order)
        assert {y: f.accession_number for y, f in picked.items()} == {2020: "0000016875-21-000010"}


def test_an_amendment_alone_fills_its_labelled_year_not_its_filing_date_year() -> None:
    amendment = _parsed("0000016875-22-000020", "10-K/A", 2021, "2022-03-15")

    assert {y: f.accession_number for y, f in _primary_filing_per_year([amendment]).items()} == {
        2021: "0000016875-22-000020"
    }


def test_the_pipeline_runs_only_the_named_tickers_in_universe_order() -> None:
    picked = select_entries(PHASE1_UNIVERSE, ["shop", "NVDA"])
    assert sorted(e.ticker for e in picked) == ["NVDA", "SHOP"]
    assert [e.ticker for e in picked] == [e.ticker for e in PHASE1_UNIVERSE if e.ticker in {"NVDA", "SHOP"}]
    assert len(select_entries(PHASE1_UNIVERSE, [])) == len(PHASE1_UNIVERSE)


def test_an_unknown_ticker_stops_the_run_before_any_fetch() -> None:
    with pytest.raises(SystemExit, match="Not in the universe: ZZZZ"):
        select_entries(PHASE1_UNIVERSE, ["NVDA", "ZZZZ"])
