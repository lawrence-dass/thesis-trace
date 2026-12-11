"""Concept-mapping spec layer (AD-2, AD-3, D8).

Guards the YAML rules themselves and the loader's invariants. Behaviour of the
rules against real filings is covered end to end by test_golden_dataset.py; what
is checked here is that the specs stay structurally sound and that the fallback
chains which cost real live-data debugging keep their exact order.
"""

from __future__ import annotations

from collections import defaultdict

import pytest
import yaml

from canonicalization import mappings
from canonicalization.mappings.engine import (
    SPECS_DIR,
    DerivationRule,
    _load_derivations,
    _load_taxonomy_rules,
    load_mapping_spec,
)
from canonicalization.taxonomies import FINANCIAL_TAXONOMIES


def _by_taxonomy_concept() -> dict[tuple[str, str], list[mappings.MappingRule]]:
    grouped: dict[tuple[str, str], list[mappings.MappingRule]] = defaultdict(list)
    for rule in mappings.MAPPING_RULES:
        # The spec's chain, not the fact's taxonomy: ifrs-full_v6's dei cover count
        # is priority 2 of the ifrs-full shares_outstanding chain (Ops 38).
        grouped[(rule.spec_taxonomy, rule.canonical_concept)].append(rule)
    return grouped


def test_every_supported_taxonomy_has_a_spec() -> None:
    """taxonomies.py declares which regimes the pipeline understands; a regime
    declared there but never mapped would ingest raw facts that silently canonicalize
    to nothing."""
    registry = yaml.safe_load((SPECS_DIR / "registry.yaml").read_text())
    assert set(registry["taxonomies"]) == set(FINANCIAL_TAXONOMIES)


def test_mapping_version_is_the_registry_version() -> None:
    registry = yaml.safe_load((SPECS_DIR / "registry.yaml").read_text())
    assert mappings.MAPPING_VERSION == registry["mapping_version"]


#: Concepts that exist for something other than the four models, so they are NOT
#: required to be mappable under both regimes. Each needs a reason, because an
#: entry here is an exemption from the both-regimes rule below.
NON_MODEL_CONCEPTS = {
    # Operand-only: feed the ebit derivation for IFRS filers that tag no
    # operating-profit line. us-gaap filers tag one directly and need neither.
    "profit_before_tax",
    "interest_expense",
    # Story 5.6: feed the near-term debt share presentation rule, not a model.
    # `total_debt` is mapped under us-gaap only BY DESIGN — no ifrs-full total is
    # on the right measurement basis (Suncor's `Borrowings` includes short-term
    # borrowings), so all three IFRS filers build it from the derivation instead.
    "near_term_debt",
    "total_debt",
    # Story 5.7: the year-by-year maturity profile. us-gaap only, and structurally
    # so — the IFRS maturity analysis is a dimensional disclosure and the
    # company-facts API exposes only non-dimensional facts, so there is nothing to
    # map for the three IFRS filers rather than something omitted.
    "debt_maturity_year_1",
    "debt_maturity_year_2",
    "debt_maturity_year_3",
    "debt_maturity_year_4",
    "debt_maturity_year_5",
    "debt_maturity_thereafter",
    # Story 6.2: free-cash-flow operands for the reverse DCF (Epic 6), a
    # ThesisTrace presentation rule rather than one of the four academic models.
    # Mapped under BOTH regimes — the exemption is about which consumer they serve,
    # not about coverage.
    "capex",
    "cash_and_equivalents",
    # Operand-only, ifrs-full only, and never a usable cash figure on their own:
    # they exist solely to be summed by the cash_plus_cash_equivalents derivation
    # for BCE, which tags the two halves separately and the combined concept never.
    # Every us-gaap filer tags the combined concept directly and needs neither.
    "cash",
    "cash_equivalents",
    # Ops 5: operand-only, us-gaap only. Summed by sga_general_plus_selling for
    # filers that report the two parts of SG&A and no total (CPB, OTEX, SHOP,
    # MSFT). Never SG&A on their own: G&A alone is what v19 got wrong.
    "general_and_administrative",
    "selling_and_marketing",
    # Ops 38: operand-only, us-gaap only. Subtracted by shares_issued_minus_treasury
    # for filers that tag no year-end outstanding count (KO FY2008-15, CPB). The
    # IFRS filers' NumberOfSharesIssued already maps to shares_outstanding itself.
    "shares_issued",
    "treasury_shares",
}


def test_both_taxonomies_cover_every_model_consumed_concept() -> None:
    """Every canonical concept the four models consume must be mappable under both
    regimes, or a filer would score differently purely because of its taxonomy.

    Concepts that serve a derivation or a presentation rule rather than a model are
    exempt and enumerated in NON_MODEL_CONCEPTS — the exemption is a listed set
    rather than a count, so adding a concept cannot quietly satisfy the assertion
    by moving a number."""
    concepts: dict[str, set[str]] = defaultdict(set)
    for rule in mappings.MAPPING_RULES:
        concepts[rule.spec_taxonomy].add(rule.canonical_concept)

    model_consumed = concepts["us-gaap"] - NON_MODEL_CONCEPTS
    assert len(model_consumed) == 18
    assert model_consumed <= concepts["ifrs-full"], (
        f"not mappable under ifrs-full: {sorted(model_consumed - concepts['ifrs-full'])}"
    )

    # Nothing may drift into a regime without being either model-consumed or a
    # declared exemption.
    for taxonomy, mapped in concepts.items():
        unexplained = mapped - model_consumed - NON_MODEL_CONCEPTS
        assert not unexplained, f"{taxonomy} maps {sorted(unexplained)} with no declared purpose"


def test_declared_non_model_concepts_are_actually_unused_by_models() -> None:
    """The exemption list above is only safe if it is true. A concept a model does
    read must not sit in it, or the both-regimes guarantee is silently waived for
    something that genuinely needs it."""
    model_inputs: set[str] = set()
    for spec_path in (SPECS_DIR.parent.parent.parent / "formulas" / "specs").glob("*.yaml"):
        spec = yaml.safe_load(spec_path.read_text())
        if spec.get("kind") == "thesistrace_presentation_rule":
            continue  # not a model
        model_inputs.update(spec.get("inputs") or [])

    overlap = NON_MODEL_CONCEPTS & model_inputs
    assert not overlap, f"declared non-model but consumed by a model: {sorted(overlap)}"


def test_priorities_are_contiguous_from_zero() -> None:
    """Priority comes from list position, so a chain must always read 0,1,2… — the
    ordering IS the fallback preference that canonicalize.rank() applies."""
    for (taxonomy, concept), rules in _by_taxonomy_concept().items():
        priorities = sorted(r.priority for r in rules)
        assert priorities == list(range(len(rules))), f"{taxonomy}:{concept} -> {priorities}"


def test_source_concept_maps_to_exactly_one_canonical_concept() -> None:
    """canonicalize.py looks up (taxonomy, concept); a duplicate would make the
    winner depend on spec load order."""
    seen: dict[tuple[str, str], str] = {}
    for rule in mappings.MAPPING_RULES:
        key = (rule.source_taxonomy, rule.source_concept)
        assert seen.get(key, rule.canonical_concept) == rule.canonical_concept
        seen[key] = rule.canonical_concept
    # An equity-component source (Ops 38) reuses its plain sibling's tag for the
    # same concept, so it is the one legitimate repeat of a key; nothing else repeats.
    plain = [r for r in mappings.MAPPING_RULES if r.equity_component is None]
    assert len(seen) == len(plain)


def test_lookup_tables_agree_with_the_rules() -> None:
    for rule in mappings.MAPPING_RULES:
        key = (rule.source_taxonomy, rule.source_concept)
        assert mappings.SOURCE_TO_CANONICAL[key] == rule.canonical_concept
        if rule.equity_component is None:
            assert mappings.SOURCE_PRIORITY[key] == rule.priority
        else:
            assert mappings.EQUITY_COMPONENT_SOURCES[(*key, rule.equity_component)] == (
                rule.canonical_concept,
                rule.priority,
            )


@pytest.mark.parametrize(
    ("taxonomy", "concept", "expected"),
    [
        # Each chain below exists because a specific filer resolved to
        # insufficient_data (or to a wrong value) without it — verified live against
        # data.sec.gov. Reordering one silently breaks that filer, so the order is
        # pinned here as well as in the spec. See the `note` on each for the story.
        (
            "us-gaap",
            "receivables",
            [
                "AccountsReceivableNetCurrent",
                "AccountsNotesAndLoansReceivableNetCurrent",
                "AccountsAndOtherReceivablesNetCurrent",
            ],
        ),
        (
            "us-gaap",
            "ppe_net",
            [
                "PropertyPlantAndEquipmentNet",
                "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
            ],
        ),
        (
            "us-gaap",
            "depreciation",
            ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation"],
        ),
        ("ifrs-full", "revenue", ["Revenue", "RevenueFromContractsWithCustomers"]),
    ],
)
def test_hard_won_fallback_chains_keep_their_order(
    taxonomy: str, concept: str, expected: list[str]
) -> None:
    rules = sorted(_by_taxonomy_concept()[(taxonomy, concept)], key=lambda r: r.priority)
    assert [r.source_concept for r in rules] == expected


@pytest.mark.parametrize(
    ("taxonomy", "concept", "expected"),
    [
        # Ops 38: year-end counts only, plain before the statement-of-equity member,
        # and no weighted-average source in either taxonomy.
        (
            "us-gaap",
            "shares_outstanding",
            [
                ("us-gaap", "CommonStockSharesOutstanding", None),
                ("us-gaap", "CommonStockSharesOutstanding", "us-gaap:CommonStockMember"),
            ],
        ),
        (
            "us-gaap",
            "treasury_shares",
            [
                ("us-gaap", "TreasuryStockShares", None),
                ("us-gaap", "TreasuryStockCommonShares", None),
                ("us-gaap", "TreasuryStockShares", "us-gaap:TreasuryStockMember"),
                ("us-gaap", "TreasuryStockCommonShares", "us-gaap:TreasuryStockCommonMember"),
            ],
        ),
        (
            "ifrs-full",
            "shares_outstanding",
            [
                ("ifrs-full", "NumberOfSharesOutstanding", None),
                ("ifrs-full", "NumberOfSharesIssued", None),
                ("dei", "EntityCommonStockSharesOutstanding", None),
            ],
        ),
    ],
)
def test_share_count_chains_are_year_end_counts_only(
    taxonomy: str, concept: str, expected: list[tuple[str, str, str | None]]
) -> None:
    rules = sorted(_by_taxonomy_concept()[(taxonomy, concept)], key=lambda r: r.priority)
    assert [(r.source_taxonomy, r.source_concept, r.equity_component) for r in rules] == expected


def test_no_share_count_reads_a_weighted_average() -> None:
    """AC 1: a weighted average is the EPS denominator, not a count at the price date."""
    shares = [
        r for r in mappings.MAPPING_RULES
        if r.canonical_concept in {"shares_outstanding", "shares_issued", "treasury_shares"}
    ]
    assert shares
    assert not [r.source_concept for r in shares if "WeightedAverage" in r.source_concept]


def test_cover_count_is_limited_to_a_40f_dated_at_year_end() -> None:
    (cover,) = [r for r in mappings.MAPPING_RULES if r.source_taxonomy == "dei"]
    assert cover.source_concept == "EntityCommonStockSharesOutstanding"
    assert cover.only_forms == ("40-F", "40-F/A")
    assert cover.exact_fiscal_year_end is True
    constraint = mappings.SOURCE_CONSTRAINTS[("dei", "EntityCommonStockSharesOutstanding")]
    assert constraint.only_forms == frozenset({"40-F", "40-F/A"})
    assert constraint.exact_fiscal_year_end is True


def test_every_rule_carries_its_verification_note() -> None:
    """A fallback (priority > 0) exists only because live data forced it. Losing the
    note that says which filer and when is how the next session re-derives it the
    hard way, or deletes it as dead weight."""
    unexplained = [
        (r.source_taxonomy, r.canonical_concept, r.source_concept)
        for r in mappings.MAPPING_RULES
        if r.priority > 0 and not r.note
    ]
    assert unexplained == []


# --- derivations -------------------------------------------------------------


def test_assets_minus_equity_derivation_is_declared() -> None:
    by_rule = {d.rule: d for d in mappings.DERIVATION_RULES}
    rule = by_rule["assets_minus_equity"]
    assert rule.canonical_concept == "total_liabilities"
    assert rule.operation == "subtract"
    assert rule.operands == ("total_assets", "stockholders_equity")
    assert rule.provenance_from == "total_assets"


def test_derivations_never_target_a_concept_they_consume() -> None:
    """A rule whose output is also its input would be self-referential; a rule
    consuming another rule's output would compound weak provenance invisibly, and
    _apply_derivations deliberately does not chain."""
    produced = {d.canonical_concept for d in mappings.DERIVATION_RULES}
    for derivation in mappings.DERIVATION_RULES:
        assert not produced.intersection(derivation.operands)


def test_gross_profit_derivation_stays_scoped_to_true_cost_of_sales_tags() -> None:
    """Re-verified against live EDGAR 2026-08-02 — this constraint is load-bearing.

    Admitting the us-gaap cost tags derives a gross profit for QSR and moves its
    Piotroski F-score 6 -> 7, and the derived figure is wrong: QSR is a franchisor,
    so `Revenues` bundles royalties, property and advertising revenue while
    CostOfGoodsAndServicesSold covers only supply-chain and company-restaurant
    sales — 49% of its total costs. The apparent year-over-year improvement is a
    revenue-mix artefact (advertising expense grew 16.4% against revenue's 7.9%).

    A future session looking at Piotroski's coverage will be tempted to add these
    tags. This test is the tripwire; the full finding is in derivations_v2.yaml.
    """
    rule = next(d for d in mappings.DERIVATION_RULES if d.canonical_concept == "gross_profit")
    constrained = dict(rule.requires_source)
    assert "cogs" in constrained, "the source constraint was removed entirely"
    assert set(constrained["cogs"]) == {"CostOfSales"}, (
        "gross_profit may only be derived from a true by-function cost-of-sales tag; "
        f"got {constrained['cogs']}"
    )


def test_derivation_operands_are_real_canonical_concepts() -> None:
    mapped = {r.canonical_concept for r in mappings.MAPPING_RULES}
    for derivation in mappings.DERIVATION_RULES:
        assert set(derivation.operands) <= mapped, derivation.rule


# --- loader guardrails -------------------------------------------------------


def _write_spec(tmp_path, name: str, body: dict, monkeypatch) -> None:
    (tmp_path / f"{name}.yaml").write_text(yaml.safe_dump(body))
    monkeypatch.setattr("canonicalization.mappings.engine.SPECS_DIR", tmp_path)
    load_mapping_spec.cache_clear()


def test_loader_rejects_a_concept_with_no_sources(tmp_path, monkeypatch) -> None:
    _write_spec(
        tmp_path,
        "bad_v1",
        {"taxonomy": "us-gaap", "spec_version": "bad_v1", "concepts": {"revenue": {"sources": []}}},
        monkeypatch,
    )
    with pytest.raises(ValueError, match="declares no sources"):
        _load_taxonomy_rules("bad_v1")


def test_loader_rejects_one_source_tag_mapped_to_two_canonical_concepts(
    tmp_path, monkeypatch
) -> None:
    """The failure mode this prevents: canonicalization silently picking whichever
    concept the spec files happened to load first."""
    _write_spec(
        tmp_path,
        "dupes_v1",
        {
            "taxonomy": "us-gaap",
            "spec_version": "dupes_v1",
            "concepts": {
                "revenue": {"sources": [{"concept": "Revenues"}]},
                "gross_profit": {"sources": [{"concept": "Revenues"}]},
            },
        },
        monkeypatch,
    )
    (tmp_path / "registry.yaml").write_text(
        yaml.safe_dump(
            {
                "mapping_version": "test_v1",
                "taxonomies": {"us-gaap": "dupes_v1"},
                "derivations": "none_v1",
            }
        )
    )
    (tmp_path / "none_v1.yaml").write_text(yaml.safe_dump({"spec_version": "none_v1", "derivations": []}))

    with pytest.raises(ValueError, match="may map to only one canonical concept"):
        load_mapping_spec()
    load_mapping_spec.cache_clear()


def test_loader_rejects_an_unknown_derivation_operation(tmp_path, monkeypatch) -> None:
    _write_spec(
        tmp_path,
        "badop_v1",
        {
            "spec_version": "badop_v1",
            "derivations": [
                {
                    "rule": "made_up",
                    "kind": "identity",
                    "canonical_concept": "ebit",
                    "operation": "interpolate",
                    "operands": ["revenue", "cogs"],
                    "provenance_from": "revenue",
                    "note": "test fixture", "rationale": "test fixture",
                }
            ],
        },
        monkeypatch,
    )
    with pytest.raises(ValueError, match="unknown derivation operation"):
        _load_derivations("badop_v1")


def test_loader_rejects_provenance_anchored_outside_the_operands(tmp_path, monkeypatch) -> None:
    """A derived fact must cite a filing it was actually built from — anchoring it to
    an unrelated concept's accession would put a real accession number on a number
    that filing does not support."""
    _write_spec(
        tmp_path,
        "badanchor_v1",
        {
            "spec_version": "badanchor_v1",
            "derivations": [
                {
                    "rule": "made_up",
                    "kind": "identity",
                    "canonical_concept": "gross_profit",
                    "operation": "subtract",
                    "operands": ["revenue", "cogs"],
                    "provenance_from": "total_assets",
                    "note": "test fixture", "rationale": "test fixture",
                }
            ],
        },
        monkeypatch,
    )
    with pytest.raises(ValueError, match="is not one of the operands"):
        _load_derivations("badanchor_v1")


def test_derivation_rule_is_frozen() -> None:
    rule = mappings.DERIVATION_RULES[0]
    assert isinstance(rule, DerivationRule)
    with pytest.raises(Exception):
        rule.operation = "add"  # type: ignore[misc]
