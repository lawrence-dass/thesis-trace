"""The one display rule for a model's aggregate score (Ops 3 → 6b → 11).

Until Ops 11 a score was formatted twice, once in TypeScript for the headline and once
here for the sentence, and these vectors were shared to hold the two together. Ops 11
removed the TypeScript formatter: the overview now carries `display_value`, built here,
and every headline and sentence prints that string. The vectors stay as this
formatter's own regression cases.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from api.schemas import LensScoreOut, VerdictItem
from explanation.score_format import _EDGE_KEYS, band_edges, format_score

VECTORS = json.loads((Path(__file__).resolve().parent / "score_format_vectors.json").read_text())


def _edges(bands: list[dict]) -> list[Decimal]:
    return [Decimal(str(b[k])) for b in bands for k in _EDGE_KEYS if isinstance(b.get(k), (int, float))]


def test_has_cases_to_run() -> None:
    assert len(VECTORS["cases"]) > 15


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda c: f"{c['model']} {c['value']}")
def test_matches_the_vectors(case) -> None:
    edges = _edges(VECTORS["bands"][case["bands"]])
    assert format_score(case["model"], case["value"], edges) == case["expected"]


def test_band_fixtures_match_the_specs() -> None:
    """The vectors' bands are the real specs' edges, so the boundary cases test real lines."""
    assert set(_edges(VECTORS["bands"]["beneish"])) == set(band_edges("beneish_v1"))
    assert set(_edges(VECTORS["bands"]["altman"])) == set(band_edges("altman_v1"))


def test_a_value_past_1e10_formats_from_its_exact_digits() -> None:
    """score_display_has_two_formatters (a): TypeScript's toFixed(6) printed .01 here.
    The overview formats the stored Decimal, so no float is ever involved."""
    assert format_score("altman", Decimal("10000000000.015")) == "10000000000.02"
    assert format_score("altman", Decimal("10000000000.025")) == "10000000000.02"  # half-even


def test_the_altman_boundary_clears_from_the_spec_alone() -> None:
    """score_display_has_two_formatters (b): OTEX FY2013's Altman 2.987 printed "2.99",
    the Safe line, when the headline's /methodology request failed and it formatted
    with no bands. display_value takes the edges from the spec on the server, so there
    is no second request to fail."""
    shown = format_score("altman", Decimal("2.987"), band_edges("altman_v1"))
    assert shown != "2.99"
    assert shown == "2.987"


@pytest.mark.parametrize("schema", [LensScoreOut, VerdictItem])
def test_a_score_never_ships_without_its_display_string(schema) -> None:
    """AC 1: the schema refuses a value without its string and a string without a value,
    rather than silently formatting the float itself."""
    common = {"model": "altman", "category": "quality_health", "fiscal_year": 2025, "band_label": None,
              "applicability": "computed"}
    if schema is LensScoreOut:
        common |= {"formula_version": "altman_v1", "signals": []}
    with pytest.raises(ValidationError):
        schema(**common, aggregate_value=2.987)
    with pytest.raises(ValidationError):
        schema(**common, aggregate_value=None, display_value="2.987")
    assert schema(**common, aggregate_value=None).display_value is None
    assert schema(**common, aggregate_value=2.987, display_value="2.987").display_value == "2.987"
