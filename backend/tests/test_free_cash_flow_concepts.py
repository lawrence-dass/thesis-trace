"""Story 6.2 — guards on the free-cash-flow operands behind the reverse DCF.

Each test here pins a finding from the live EDGAR verification of 2026-08-07
(`engineering-findings.yaml` -> `story_6_2_live_verification`). They are guards on
JUDGEMENTS, not on arithmetic: every one of them encodes a tag that was considered
and deliberately accepted or rejected, so a later edit cannot quietly reverse the
decision without the reasoning resurfacing.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from canonicalization.mappings import DERIVATION_RULES, MAPPING_RULES

SPECS = Path(__file__).resolve().parents[1] / "canonicalization" / "mappings" / "specs"

#: Tags a filer files that LOOK like the concept and are not it.
REJECTED_CAPEX_TAGS = {"CapitalExpendituresIncurredButNotYetPaid"}


def _sources(concept: str, taxonomy: str | None = None) -> list[str]:
    return [
        r.source_concept
        for r in MAPPING_RULES
        if r.canonical_concept == concept and (taxonomy is None or r.source_taxonomy == taxonomy)
    ]


@pytest.mark.parametrize("tag", sorted(REJECTED_CAPEX_TAGS))
def test_accrual_capex_tags_are_never_a_capex_source(tag: str) -> None:
    """`CapitalExpendituresIncurredButNotYetPaid` is capex INCURRED BUT UNPAID at the
    balance-sheet date — an accrual disclosure, not a cash outflow. Free cash flow
    subtracts capex from `cash_from_operations`, a cash figure, so admitting it would
    mix bases and double-count.

    Load-bearing rather than theoretical: confirmed live 2026-08-07 that SHOP tags it
    for 8 years and QSR for 4, so it is genuinely present and genuinely tempting."""
    assert tag not in _sources("capex"), (
        f"{tag} is an accrual disclosure, not cash capex — see us-gaap_v7.yaml"
    )


def test_otex_capex_variant_is_mapped() -> None:
    """OTEX has NEVER tagged PaymentsToAcquirePropertyPlantAndEquipment. Its only
    capex tag is PaymentsToAcquireProductiveAssets (FY2007-2026, 20 years, live
    2026-08-07). Checking the common tag alone reports OTEX as having no capex —
    the documented 'filers use different variants' trap."""
    assert "PaymentsToAcquireProductiveAssets" in _sources("capex", "us-gaap")


def test_cash_excludes_restricted_cash_by_priority() -> None:
    """The unrestricted tag must win outright wherever a filer files it. The
    restricted-inclusive tag is a FALLBACK for QSR's post-FY2018 years only, and
    priority is list position — so an ordering flip would silently switch every
    filer onto the wrong basis."""
    us_gaap = _sources("cash_and_equivalents", "us-gaap")
    assert us_gaap[0] == "CashAndCashEquivalentsAtCarryingValue"
    assert us_gaap.index("CashAndCashEquivalentsAtCarryingValue") < us_gaap.index(
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
    )


def test_suncor_has_no_capex_source_and_that_is_not_a_coverage_bug() -> None:
    """Suncor tags no PP&E purchase FLOW at all — only intangibles additions and
    balance-sheet PP&E stock (live 2026-08-07). It is therefore insufficient_data for
    the whole reverse-DCF capability, and the intangibles tag is deliberately NOT a
    fallback: a partial base against a full one, the error the QSR gross-profit
    re-verification refused.

    Pinned so the absence is never later mistaken for a mapping gap and 'fixed'."""
    ifrs_capex = _sources("capex", "ifrs-full")
    assert ifrs_capex == ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"]
    assert not any("Intangible" in s for s in ifrs_capex), (
        "an intangibles-additions tag would understate capex and overstate free cash flow"
    )


def test_suncor_operating_cash_flow_fallback_is_like_for_like_from_v5() -> None:
    """Ops 43: Suncor's `CashFlowsFromUsedInOperations` is its FINAL operating line
    (filed statements, FY2016/2017/2020/2021/2025), so ifrs-full_v5 drops the flag v4
    put on it from the tag's IFRS definition. v4 stays as written (AD-2), and the
    other two flagged Suncor sources keep their flag."""
    from canonicalization.mappings import SOURCE_MISMATCH
    from canonicalization.mappings.engine import _load_taxonomy_rules

    def flagged(version: str) -> set[tuple[str, str]]:
        return {(r.canonical_concept, r.source_concept)
                for r in _load_taxonomy_rules(version) if not r.like_for_like}

    cfo = ("cash_from_operations", "CashFlowsFromUsedInOperations")
    assert cfo in flagged("ifrs-full_v4")
    assert flagged("ifrs-full_v5") == flagged("ifrs-full_v4") - {cfo}
    assert ("ifrs-full", "CashFlowsFromUsedInOperations") not in SOURCE_MISMATCH
    assert ("ifrs-full", "CostOfInventoriesRecognisedAsExpenseDuringPeriod") in SOURCE_MISMATCH
    # Still the fallback, in the same place: no figure moves.
    assert _sources("cash_from_operations", "ifrs-full") == [
        "CashFlowsFromUsedInOperatingActivities", "CashFlowsFromUsedInOperations",
    ]


def test_bce_cash_comes_from_a_derivation_not_a_fallback() -> None:
    """BCE tags `Cash` and `CashEquivalents` separately and the combined concept
    never, so its cash figure is COMPUTED. The rule must be an identity — cash and
    equivalents is defined as exactly those two components — and must anchor its
    provenance, because a derived value may never wear a filed-line citation
    (AD-19)."""
    rule = next((r for r in DERIVATION_RULES if r.rule == "cash_plus_cash_equivalents"), None)
    assert rule is not None, "BCE has no cash figure at all without this rule"
    assert rule.canonical_concept == "cash_and_equivalents"
    assert rule.operation == "add"
    assert list(rule.operands) == ["cash", "cash_equivalents"]
    assert rule.provenance_from == "cash"


def test_the_operand_concepts_are_ifrs_only_and_never_us_gaap() -> None:
    """`cash` and `cash_equivalents` are halves, not figures. Mapping either under
    us-gaap would let a filer that tags the combined concept resolve a partial value
    and read as though it were the company's cash."""
    assert _sources("cash", "us-gaap") == []
    assert _sources("cash_equivalents", "us-gaap") == []
    assert _sources("cash", "ifrs-full") == ["Cash"]
    assert _sources("cash_equivalents", "ifrs-full") == ["CashEquivalents"]


def test_cash_tags_agree_wherever_a_filer_files_both() -> None:
    """THE GUARD BEHIND THE RESTRICTED-CASH FALLBACK, and the one that matters most.

    Admitting CashCashEquivalentsRestrictedCash... rests on a FILER-SPECIFIC proof:
    QSR files both tags in FY2016-2018 and they are identical to the dollar
    (1,476M / 1,097M / 913M, difference exactly 0), so QSR carries no restricted cash
    and the fallback IS its unrestricted cash.

    That proof does not generalise. For a filer with real restricted cash the fallback
    overstates cash, which understates enterprise value, which understates the implied
    growth rate — a silent error in the FLATTERING direction.

    This test pins the recorded evidence so the assumption is visible and dated. The
    live equality check belongs in the golden dataset (Story 6.7), which has real
    stored values to compare; here we assert that the fallback is documented as
    conditional rather than presented as equivalent."""
    spec = yaml.safe_load((SPECS / "us-gaap_v7.yaml").read_text())
    sources = spec["concepts"]["cash_and_equivalents"]["sources"]
    fallback = next(
        s for s in sources
        if s["concept"] == "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
    )
    note = fallback.get("note", "")
    assert "FILER-SPECIFIC" in note, (
        "the restricted-inclusive fallback must state that its equality proof is "
        "filer-specific — a future filer with real restricted cash breaks it"
    )
    assert "1,476M" in note, "the note must carry the overlap-year evidence it rests on"


def test_mapping_version_bumped_for_a_real_mapping_change() -> None:
    """AD-2: new concepts are a mapping CHANGE, so the version must move and the
    stored facts under earlier versions must stay addressable by their own specs.

    The version is pinned by name on purpose — a bump should be a deliberate edit
    here, not something that rides along with a spec change. Last moved 2026-09-20
    for concepts_v18 (Story 13.4a: QSR's segment brands and a `kind` per member),
    then 2026-10-08 for concepts_v19 (Story 13.4b: axis-scoped exclusions, also no
    figure). concepts_v18 was the first bump in this history that changes NO figure, which is not
    a reason to skip it: us-gaap_v16 is already stamped on rows in a real database,
    and a spec is frozen the moment any database stamps its version.

    The superseded-spec list below is pinned too, and has to grow with each bump —
    an earlier version of this docstring claimed it was derived from the registry's
    history, which it never was. Add the outgoing spec to it when moving the pin
    above; a spec silently deleted is an AD-2 failure this test exists to catch.
    """
    registry = yaml.safe_load((SPECS / "registry.yaml").read_text())
    # concepts_v22 (2026-12-10, Ops 43): ifrs-full_v5 drops the like_for_like flag
    # from Suncor's operating-cash-flow fallback, verified as its final operating
    # line. Changes NO figure, only which Suncor runs carry a caveat.
    # concepts_v23 (2026-12-11, Ops 38): shares_outstanding is the year-end count or
    # none; the weighted-average fallback leaves both taxonomies.
    # concepts_v24 (same day, Ops 38 decision 8): the share-count sources v23 added
    # count only from the year's own annual report (split-restated comparatives).
    assert registry["mapping_version"] == "concepts_v24"
    assert registry["taxonomies"]["us-gaap"] == "us-gaap_v22"
    assert registry["taxonomies"]["ifrs-full"] == "ifrs-full_v6"
    assert registry["derivations"] == "derivations_v7"

    # Superseded specs must stay on disk: stored canonical_facts rows carry the
    # version they were written under, and resolving them means reading that
    # version's spec. Listed explicitly rather than derived — a first attempt
    # generated the range 1..latest and failed, because the YAML specs only begin at
    # us-gaap_v4 (concepts_v1-v3 predate the engine's extraction from Python tuples,
    # PR #31). Deriving the list encoded an assumption the file layout never met.
    for superseded in (
        "us-gaap_v4.yaml",
        "us-gaap_v5.yaml",
        "us-gaap_v6.yaml",
        "us-gaap_v7.yaml",
        "us-gaap_v8.yaml",
        "us-gaap_v9.yaml",
        "us-gaap_v10.yaml",
        "us-gaap_v11.yaml",
        "us-gaap_v12.yaml",
        "us-gaap_v13.yaml",
        "us-gaap_v14.yaml",
        "us-gaap_v15.yaml",
        "us-gaap_v16.yaml",
        "us-gaap_v17.yaml",
        "us-gaap_v18.yaml",
        "us-gaap_v19.yaml",
        "us-gaap_v20.yaml",
        "us-gaap_v21.yaml",
        "ifrs-full_v1.yaml",
        "ifrs-full_v2.yaml",
        "ifrs-full_v3.yaml",
        "ifrs-full_v4.yaml",
        "ifrs-full_v5.yaml",
        "derivations_v1.yaml",
        "derivations_v2.yaml",
        "derivations_v3.yaml",
        "derivations_v4.yaml",
        "derivations_v5.yaml",
        "derivations_v6.yaml",
    ):
        assert (SPECS / superseded).exists(), (
            f"{superseded} was deleted — stored facts under earlier mapping versions "
            "still point at it (AD-2)"
        )


def test_capex_is_flagged_non_negative_under_us_gaap() -> None:
    """otex_capex_sign_error_fy2007_fy2009: capex is definitionally a cash-outflow
    magnitude (`cash_from_operations - capex` in reverse_dcf_v1.yaml assumes it is
    never negative), and OTEX's own FY2009 10-K disagreed with that definition for
    two of its earliest years. Pinned so a future spec edit cannot silently drop
    the flag and reintroduce the sign bug."""
    spec = yaml.safe_load((SPECS / "us-gaap_v12.yaml").read_text())
    assert spec["concepts"]["capex"]["non_negative"] is True


def test_zts_no_longer_excluded_from_the_restricted_cash_fallback() -> None:
    """zts_stale_reverse_dcf_cash_gap: Story 12.3 excluded ZTS from this fallback
    reasoning from the tag's NAME plus ZTS's nonzero RestrictedCashCurrent, never
    checked against ZTS's own overlap-year values. Checked live 2026-09-02: the
    fallback tag equals ZTS's primary cash tag exactly in both years they overlap
    (FY2017, FY2018) despite nonzero restricted cash both years — the same
    "PROVEN equal, not assumed" shape the QSR proof already uses for this same
    source. ZTS's primary tag stops after FY2018, so the stale exclusion had been
    silently freezing ZTS's entire reverse-DCF card at FY2017 data. Pinned so a
    future edit cannot silently reintroduce the exclusion without the evidence
    that disproved it resurfacing here."""
    us_gaap = [
        r for r in MAPPING_RULES
        if r.canonical_concept == "cash_and_equivalents"
        and r.source_taxonomy == "us-gaap"
        and r.source_concept == "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
    ]
    assert len(us_gaap) == 1
    assert us_gaap[0].excludes_issuers == ()

    spec = yaml.safe_load((SPECS / "us-gaap_v12.yaml").read_text())
    sources = spec["concepts"]["cash_and_equivalents"]["sources"]
    fallback = next(
        s for s in sources
        if s["concept"] == "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"
    )
    assert "excludes_issuers" not in fallback
    note = fallback.get("note", "")
    assert "1,564,000,000 = 1,564,000,000" in note, (
        "the note must carry the overlap-year evidence the exclusion's removal rests on"
    )
    assert "1,602,000,000 = 1,602,000,000" in note


def test_otex_fy2009_10k_cannot_reach_shares_outstanding() -> None:
    """otex_shares_outstanding_scale_error_fy2007_fy2009: OTEX's FY2009 10-K
    (accession 0001193125-09-179839, its first-ever XBRL filing — the same
    filing behind otex_capex_sign_error_fy2007_fy2009) mis-scaled
    WeightedAverageNumberOfSharesOutstandingBasic by 1000x for FY2007 and
    FY2009. Live-verified impact: understated market value of equity by
    1000x, flipping the stored Altman Z-Score from 3.189 (Safe) to 0.927
    (Distress).

    us-gaap_v12-v20 excluded that one accession from the weighted-average
    fallback. Ops 38 (us-gaap_v21) removed the fallback itself, which closes the
    path for every filing; this pins that no weighted-average source returns, and
    that the superseded spec still records the evidence (AD-2)."""
    assert not [
        r for r in MAPPING_RULES
        if r.canonical_concept == "shares_outstanding"
        and r.source_concept == "WeightedAverageNumberOfSharesOutstandingBasic"
    ]

    spec = yaml.safe_load((SPECS / "us-gaap_v12.yaml").read_text())
    sources = spec["concepts"]["shares_outstanding"]["sources"]
    fallback = next(
        s for s in sources
        if s["concept"] == "WeightedAverageNumberOfSharesOutstandingBasic"
    )
    assert fallback["excludes_accessions"] == ["0001193125-09-179839"]
    note = fallback.get("note", "")
    assert "3.189" in note and "0.927" in note, (
        "the note must carry the live Altman-classification evidence the exclusion rests on"
    )
