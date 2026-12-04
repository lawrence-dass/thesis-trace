"""Story 13.7b: why a filer shows no acquired brands, declared as data (D-ab)."""

import pytest

from brands.coverage import BRAND_COVERAGE, SPEC_PATH, parse_brand_coverage
from pipeline.universe import PHASE1_UNIVERSE

OTEX, SHOP, CP = "0001002638", "0001594805", "0000016875"
BCE, SU, CCJ = "0000718940", "0000311337", "0001009001"
CPB, QSR, ZTS = "0000016732", "0001618756", "0001555280"
KO, NKE = "0000021344", "0000320187"


def test_declared_reasons_are_exactly_the_surveyed_filers():
    assert {cik: a.reason_code for cik, a in BRAND_COVERAGE.filers.items()} == {
        OTEX: "no_brand_intangibles",
        SHOP: "no_brand_intangibles",
        CP: "no_brand_intangibles",
        BCE: "out_of_scope_ifrs",
        SU: "out_of_scope_ifrs",
        CCJ: "out_of_scope_ifrs",
    }


def test_an_unreviewed_filer_is_never_said_to_have_no_brands():
    for cik in (KO, NKE):
        absence = BRAND_COVERAGE.absence_for(cik)
        assert absence.reason_code == "not_reviewed"
        assert "does not mean it holds no brands" in absence.note


def test_every_declared_filer_is_in_the_universe():
    universe = {e.cik for e in PHASE1_UNIVERSE if e.cik}
    assert set(BRAND_COVERAGE.filers) <= universe


def test_the_brand_filers_are_not_declared_absent():
    for cik in (CPB, QSR, ZTS):
        assert cik not in BRAND_COVERAGE.filers


def test_the_version_is_the_file_name():
    assert BRAND_COVERAGE.coverage_version == SPEC_PATH.stem == "brand_coverage_v1"


_ENTRY = "reason_code: {code}\n    note: A note.\n    source: a source"


def _spec(filers: str = "", undeclared_code: str = "not_reviewed") -> str:
    return (
        "coverage_version: brand_coverage_v1\n"
        f"filers:{filers or ' {}'}\n"
        f"undeclared:\n  {_ENTRY.format(code=undeclared_code).replace(chr(10) + '    ', chr(10) + '  ')}\n"
    )


def _filer(cik: str, code: str = "no_brand_intangibles") -> str:
    return f'\n  "{cik}":\n    {_ENTRY.format(code=code)}'


def test_a_minimal_spec_parses():
    spec = parse_brand_coverage(_spec(_filer(OTEX)), brand_filers=())
    assert spec.absence_for(OTEX).reason_code == "no_brand_intangibles"
    assert spec.absence_for(KO).reason_code == "not_reviewed"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (_spec(_filer(CPB)), "has brand members but is declared absent"),
        (_spec(_filer(OTEX, "no_brands")), "unknown reason_code"),
        (_spec(_filer(OTEX, "not_reviewed")), "which is the default"),
        (_spec(undeclared_code="no_brand_intangibles"), "undeclared must be not_reviewed"),
        (_spec(_filer(OTEX) + _filer(OTEX)), "declared twice"),
        (_spec("\n  1002638:\n    " + _ENTRY.format(code="no_brand_intangibles")), "quoted 10-digit CIK"),
        (_spec(_filer(OTEX).replace("source: a source", "sorce: a source")), "must declare exactly"),
    ],
)
def test_a_malformed_spec_is_refused(text, message):
    with pytest.raises(ValueError, match=message):
        parse_brand_coverage(text, brand_filers={CPB})
