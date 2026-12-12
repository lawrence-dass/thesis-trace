"""Versioned concept-mapping spec loader (AD-2, AD-3).

Maps source XBRL concepts to ThesisTrace canonical concepts. The rules themselves
are DATA in `specs/*.yaml`, one spec per taxonomy plus a shared derivations spec,
tied together by `specs/registry.yaml`. This mirrors `formulas/engine.py` +
`formulas/specs/`: adding a taxonomy or a fallback tag is a spec edit, not a code
edit, and the rules stay reviewable by someone who does not read Python.

A mapping change produces a NEW version, never an in-place edit (AD-2) — see the
procedure at the top of `specs/registry.yaml`. Rules are seeded into the
`concept_mappings` table so canonicalization is reproducible and auditable.

Priority is derived from LIST ORDER within a concept's `sources`, so a fallback
chain cannot drift out of sync with the priority numbers that order it.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ConceptMapping

SPECS_DIR = Path(__file__).parent / "specs"

# Operations a derivation may declare. Deliberately tiny: a derivation must be an
# identity that holds by definition, or a decision recorded with its rationale in
# the spec (see specs/derivations_v2.yaml). An unknown operation raises rather than
# silently skipping a concept the pipeline expects.
DERIVATION_OPERATIONS = frozenset({"subtract", "add"})

# How a derivation is characterised on the public methodology page. `decision` means
# ThesisTrace chose among defensible alternatives that give different numbers, which a
# user is entitled to see and disagree with (D8 consequence 3). `identity` means the
# rule is true by definition once its operands are the right measurements.
DERIVATION_KINDS = frozenset({"identity", "decision"})

# Dimensioned concepts normally describe an annual balance or flow, but
# acquisition accounting also carries event-dated facts (often as a zero-length
# start/end period on the acquisition date). Keep that distinction in the spec
# so canonicalization does not infer it from a tag name.
DIMENSIONED_PERIOD_POLICIES = frozenset({"fiscal_year_end", "event"})


@dataclass(frozen=True)
class MappingRule:
    canonical_concept: str
    source_taxonomy: str
    source_concept: str
    priority: int = 0  # lower wins when multiple source concepts map to one canonical
    note: str | None = None
    # False when this tag measures something meaningfully different from the concept's
    # primary source — an IAS 1 by-nature variant, say. The value is correct and used;
    # what it is not is strictly comparable to another filer's. Surfaced as a score
    # caveat rather than suppressed, since ThesisTrace shows models side by side.
    like_for_like: bool = True
    mismatch_reason: str | None = None
    # CIKs for which this source must NEVER resolve, even though the tag is a safe,
    # proven fallback for every OTHER issuer that files it. Distinct from
    # like_for_like/mismatch_reason, which ANNOTATES a value that is still correct to
    # use — this SUPPRESSES a value that would be wrong for the excluded issuer
    # specifically. First needed for ZTS (Story 12.3): the restricted-cash-inclusive
    # tag is proven equal to unrestricted cash for QSR (3 overlap years, exact match)
    # but ZTS discloses real restricted cash ($2-6M) in the same years the fallback
    # would otherwise fire, which the QSR proof does not cover and cannot extend to.
    excludes_issuers: tuple[str, ...] = ()
    # Accession numbers whose facts must NEVER resolve for this source, even though
    # the tag is a safe, proven source for every OTHER filing of this concept —
    # including every OTHER filing by the SAME issuer. Distinct from
    # excludes_issuers (which suppresses a tag for an issuer across its whole
    # history because the TAG itself measures the wrong thing for that issuer) —
    # this suppresses one SPECIFIC FILING whose own tagged data for this concept is
    # wrong, confirmed by comparing it against the issuer's own later, corrected
    # comparatives. First needed for OTEX's shares_outstanding (v12):
    # otex_shares_outstanding_scale_error_fy2007_fy2009 — its FY2009 10-K (its
    # first-ever XBRL filing, accession 0001193125-09-179839) mis-scaled
    # WeightedAverageNumberOfSharesOutstandingBasic by 1000x for the years it
    # originally reports, self-corrected in every later filing's comparative
    # column with no formal amendment.
    excludes_accessions: tuple[str, ...] = ()
    # A property of the CANONICAL CONCEPT, not of any one source tag — declared on
    # the concept body (`capex: {non_negative: true, ...}`) and copied onto every
    # source rule generated for it, same pattern as `note` falling back to the
    # body's own note. True for a concept that is definitionally a magnitude (a
    # cash outflow can never be negative) where a filer's own sign convention has
    # been found to disagree with that definition. canonicalize.py takes abs(value)
    # for these concepts at selection time. First needed for capex (v10):
    # otex_capex_sign_error_fy2007_fy2009.
    non_negative: bool = False
    # Ops 38, the ONE exception to AD-3 rule 0 (see EQUITY_COMPONENTS_AXIS below).
    # When set, this source admits only a fact whose dimensions are exactly
    # {StatementEquityComponentsAxis: <this member>}. That fact is the company total
    # for the share-count column of the statement of equity, so it can source an
    # undimensioned share count. Every other dimensioned fact is still never a
    # candidate. Indexed apart from the undimensioned sources (it shares their
    # (taxonomy, concept) key), and the loader requires it to follow the
    # undimensioned source of the same tag, so it never outranks the plain fact.
    equity_component: str | None = None
    # The fact must be dated EXACTLY on a fiscal year end that an original annual
    # filing declares, not within the ±10-day window the duration path uses: an
    # instant balance one day off is a different date's balance (2026-09-11
    # learning). Implied by `equity_component`.
    exact_fiscal_year_end: bool = False
    # Only facts filed in these form types are candidates. First needed for the
    # cover-page share count (Ops 38): Form 40-F asks for it "as of the close of the
    # period covered by the annual report", while a 10-K's is the count at the latest
    # practicable date before filing, which is a different date.
    only_forms: tuple[str, ...] = ()
    # Only a fact from the annual report OF the fact's own year is a candidate, never
    # a later report's comparative (Ops 38 decision 8). A later report restates a
    # share count for any split since, while the price it is paired with is the
    # unadjusted close of that year: SHOP FY2021 read 1,258,971,590 from the FY2024
    # 10-K against a pre-split $1,377.39. Implied by `equity_component`.
    originally_filed_only: bool = False
    # The spec whose chain this rule belongs to. Equal to source_taxonomy except for
    # a source that names another taxonomy (ifrs-full_v6's dei cover count), whose
    # priority is still its position in THIS spec's list.
    spec_taxonomy: str = ""


# Ops 38: the axis and members whose facts may source an undimensioned share count.
# On StatementEquityComponentsAxis the CommonStock and TreasuryStock members carry
# the COMPANY's share count in the statement of equity (SHOP FY2025: 1,303,904,301
# on the CommonStockMember = Class A + Class B + the founder share). A fact carrying
# this axis AND another axis (NKE's class axis) is a per-class figure and is NOT
# admitted. Changing either set widens AD-3's exception and needs the same review.
EQUITY_COMPONENTS_AXIS = "us-gaap:StatementEquityComponentsAxis"
EQUITY_COMPONENT_MEMBERS = frozenset(
    {
        "us-gaap:CommonStockMember",
        "us-gaap:TreasuryStockMember",
        "us-gaap:TreasuryStockCommonMember",
    }
)
SHARE_COUNT_CONCEPTS = frozenset({"shares_outstanding", "shares_issued", "treasury_shares"})


@dataclass(frozen=True)
class SourceConstraint:
    """Selection limits a source places on its facts beyond the shared filters."""

    exact_fiscal_year_end: bool = False
    only_forms: frozenset[str] = frozenset()
    originally_filed_only: bool = False


@dataclass(frozen=True)
class DimensionedRule:
    """A canonical concept read from a fact that carries an explicit XBRL member.

    Keyed by (taxonomy, source_concept, axis, member) rather than by concept
    alone, because one source concept means different things under different
    members: IndefiniteLivedIntangibleAssetsExcludingGoodwill under a brand
    member is that brand's carrying value, and under CPB's
    within-10%-coverage member it is an aggregate over whichever trade names
    qualify. Keying on the concept would have to pick one and mis-file the other.
    """

    canonical_concept: str
    source_taxonomy: str
    source_concept: str
    axis: str
    priority: int = 0
    note: str | None = None
    period_policy: str = "fiscal_year_end"
    # CIKs this concept resolves for. Empty = every filer, which is right for a
    # concept every filer tags per member. Non-empty where the live check found
    # the concept is NOT member-tagged by some filers: ZTS tags impairment
    # consolidated-only and QSR tags none, so resolving a per-brand impairment
    # for them would attribute a company-level write-down to a single brand.
    # The spec's prose said so before this field existed and the engine ignored
    # it — the conformance rule, caught by the first live smoke test.
    issuers: tuple[str, ...] = ()


@dataclass(frozen=True)
class BrandMember:
    """One real-world brand, under every member name its filer has used for it.

    `aliases` is a per-era list, not a convenience: CPB renames its own members
    between filings (story_13_3_brand_member_live_verification), so a member
    verified against the newest filing silently covers none of the earlier
    years — the same class as the original shares_outstanding bug. Members are
    keyed by CIK because a `cpb:` or `qsr:` tag lives in that filer's own
    extension namespace and is meaningless for any other filer.

    `maps_to` redirects a member to a dimensioned concept other than the brand
    default, for members that are not brands (CPB's within-10%-coverage
    disclosure shares its source concept with per-brand carrying value).
    `canonical_concepts` is an explicit allow-list for residual or aggregate
    members that should resolve only to selected concepts.

    `kind` says what the member IS, so a reader never has to infer it from the
    label. ZTS's `brands` is a case in point: its note called it "one aggregate
    Brands member rather than naming individual acquired brands" while the mapping
    filed it as a named brand, and the only thing standing between that note and a
    consumer was a word-blacklist over the label, which "Brands" passes.
    `segment_scoped` means THIS member does not name the brand at all — the brand
    is on `brand_axis`, declared under `segment_brand_members` (Story 13.4a).
    """

    issuer_cik: str
    member_key: str
    label: str
    aliases: tuple[str, ...]
    kind: str = "named_brand"
    brand_axis: str | None = None
    maps_to: str | None = None
    canonical_concepts: tuple[str, ...] = ()
    note: str | None = None
    # Set only for `segment_members` (Story 13.5a): the member resolves rules on
    # THIS axis only. A brand member leaves it None and resolves on any axis its
    # rules declare, as before.
    axis: str | None = None


@dataclass(frozen=True)
class SegmentBrandMember:
    """A brand carried on a SECOND axis of the same fact (Story 13.4a).

    QSR is why this exists: all 30 of its stored rows share member_key
    `trade_names`, and each one's brand is the segment member inside the same
    context (story_13_3_multi_axis_member_identity_verified). Read-time identity
    only — nothing here changes which canonical concept a fact resolves to, or
    what canonicalization writes.

    `aliases` is a per-era list for the same reason it is one on BrandMember. Note
    the asymmetry this does NOT fix: `_dimension_identity` normalizes the MAPPED
    axis into context_key at write time, and this axis is left verbatim, so a
    rename here resolves to one brand on READ while still writing a second current
    row. Closing that needs a migration and a backfill, and is deliberately not
    this story's.
    """

    issuer_cik: str
    axis: str
    brand_key: str
    label: str
    aliases: tuple[str, ...]
    kind: str = "named_brand"
    note: str | None = None


@dataclass(frozen=True)
class ExcludedMember:
    """A member the spec KNOWS and deliberately does not map.

    The third state between mapped and unknown. An unknown member on a mapped
    source raises `unmapped_member`, which is right for a gap nobody has looked
    at and wrong for a recorded decision: without this, a decision such as "ZTS's
    in-process R&D is not a brand" would surface as a needs_review warning every
    night (story_13_3_zts_non_brand_intangibles_land_as_brand_value). Scoped per
    filer like BrandMember, because an exclusion is a claim about that filer's
    own tagging.

    Scoped per AXIS too (Story 13.4b), because an exclusion is a claim about where
    the member was actually observed: ZTS's in-process R&D was verified on the
    indefinite-lived axis and says nothing about the same standard member on any
    other. `source_concepts`, when declared, narrows it further to the concepts it
    was observed on; empty means every concept a rule reads on that axis. `axis`
    has no default on purpose — a default would let a constructed exclusion claim
    an axis nobody checked.
    """

    issuer_cik: str
    member_key: str
    aliases: tuple[str, ...]
    reason: str
    axis: str
    source_concepts: tuple[str, ...] = ()


@dataclass(frozen=True)
class DerivationRule:
    """A canonical concept COMPUTED from other canonical concepts, not read from a
    filed tag. `rule` is the name recorded on CanonicalFact.derivation."""

    rule: str
    kind: str
    canonical_concept: str
    operation: str
    operands: tuple[str, ...]
    provenance_from: str
    # Maintainer-facing; may cite decision records and file paths.
    note: str | None = None
    # PUBLISHED verbatim on the public methodology page — must stand alone.
    rationale: str | None = None
    # operand -> source concepts it must have resolved from for this rule to fire.
    # An operand can be canonically correct yet measure the wrong thing: Suncor's
    # cogs comes from an inventories-only by-nature tag, so deriving gross profit
    # from it would OVERSTATE margin. Absent = the operand's source is unconstrained.
    requires_source: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def expression(self) -> str:
        """`a + b` / `a - b`, generated from the operands so the published formula
        cannot drift from the one actually applied."""
        symbol = {"add": "+", "subtract": "-"}[self.operation]
        return f" {symbol} ".join(self.operands)


@dataclass(frozen=True)
class MappingSpec:
    mapping_version: str
    rules: tuple[MappingRule, ...]
    derivations: tuple[DerivationRule, ...]
    source_to_canonical: dict[tuple[str, str], str]
    source_priority: dict[tuple[str, str], int]
    # (taxonomy, source concept) -> why a fact from it is not strictly comparable.
    source_mismatch: dict[tuple[str, str], str]
    # (taxonomy, source concept) -> CIKs for which this source must never resolve.
    source_excluded_issuers: dict[tuple[str, str], frozenset[str]]
    # (taxonomy, source concept) -> accession numbers whose facts must never resolve
    # for this source, regardless of issuer (an accession already implies one).
    source_excluded_accessions: dict[tuple[str, str], frozenset[str]]
    # Canonical concepts that are definitionally non-negative magnitudes — a filer's
    # own sign convention has been found to disagree with the definition for at
    # least one of them. Consulted by canonicalize.py to abs() the value at
    # selection time, before the ambiguity check.
    non_negative_concepts: frozenset[str]
    # (taxonomy, source concept) -> exact-date / form limits, for the sources that set any.
    source_constraints: dict[tuple[str, str], SourceConstraint]
    # (taxonomy, source concept, equity-component member) -> (canonical concept,
    # priority). The only dimensioned facts an undimensioned concept may read.
    equity_component_sources: dict[tuple[str, str, str], tuple[str, int]]
    # Dimensioned rules, and the members they resolve through.
    dimensioned_rules: tuple[DimensionedRule, ...]
    brand_members: tuple[BrandMember, ...]
    segment_brand_members: tuple[SegmentBrandMember, ...]
    segment_members: tuple[BrandMember, ...]
    excluded_members: tuple[ExcludedMember, ...]
    # (issuer_cik, taxonomy, source concept, axis, member AS FILED) -> (canonical
    # concept, member_key). Keyed by issuer because a generic member such as
    # us-gaap:TradeNamesMember can be used by two filers for different assets,
    # and by the member as filed because that is what a raw fact carries — the
    # stable member_key comes back OUT of the lookup, which is what makes a
    # filer's rename invisible downstream.
    member_resolution: dict[tuple[str, str, str, str, str], tuple[str, str]]
    # Selection metadata for the resolved dimensioned raw key. Kept beside,
    # rather than embedded in, member_resolution so existing callers retain the
    # concise (canonical concept, stable member key) lookup result.
    member_source_priority: dict[tuple[str, str, str, str, str], int]
    member_period_policy: dict[tuple[str, str, str, str, str], str]


def _load_taxonomy_rules(spec_version: str) -> tuple[MappingRule, ...]:
    path = SPECS_DIR / f"{spec_version}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Mapping spec not found: {path}")
    data = yaml.safe_load(path.read_text())
    taxonomy = data["taxonomy"]

    rules: list[MappingRule] = []
    for canonical_concept, body in data["concepts"].items():
        sources = body["sources"]
        if not sources:
            raise ValueError(f"{path.name}: {canonical_concept} declares no sources")
        # List position is the priority — the fallback chain orders itself.
        for priority, source in enumerate(sources):
            source_taxonomy = source.get("taxonomy", taxonomy)
            member = source.get("equity_component")
            if member is not None:
                _check_equity_component(path.name, canonical_concept, source_taxonomy, source, sources[:priority])
            only_forms = tuple(source.get("only_forms") or ())
            if only_forms and not all(isinstance(f, str) and f for f in only_forms):
                raise ValueError(f"{path.name}: {canonical_concept} only_forms must list form types")
            rules.append(
                MappingRule(
                    canonical_concept=canonical_concept,
                    source_taxonomy=source_taxonomy,
                    source_concept=source["concept"],
                    priority=priority,
                    note=source.get("note") or body.get("note"),
                    like_for_like=source.get("like_for_like", True),
                    mismatch_reason=source.get("mismatch_reason"),
                    excludes_issuers=tuple(source.get("excludes_issuers") or ()),
                    excludes_accessions=tuple(source.get("excludes_accessions") or ()),
                    non_negative=body.get("non_negative", False),
                    equity_component=member,
                    exact_fiscal_year_end=member is not None or bool(source.get("exact_fiscal_year_end", False)),
                    only_forms=only_forms,
                    originally_filed_only=member is not None or bool(source.get("originally_filed_only", False)),
                    spec_taxonomy=taxonomy,
                )
            )
    return tuple(rules)


def _check_equity_component(
    spec_name: str, canonical_concept: str, source_taxonomy: str, source: dict, earlier: list[dict]
) -> None:
    """Reject any equity_component source outside AD-3's one exception (Ops 38).

    The limits are checked here, at load, so a spec cannot widen the exception
    by accident: a share-count concept only, a us-gaap tag only (the axis is
    us-gaap's), a declared member only, and ranked after the undimensioned
    source of the same tag, so the plain fact always wins when both exist.
    """
    member = source["equity_component"]
    where = f"{spec_name}: {canonical_concept} equity_component {member!r}"
    if canonical_concept not in SHARE_COUNT_CONCEPTS:
        raise ValueError(
            f"{where}: only share counts may read the statement-of-equity axis "
            f"({sorted(SHARE_COUNT_CONCEPTS)}); AD-3 rule 0 still holds for every other concept"
        )
    if source_taxonomy != "us-gaap":
        raise ValueError(f"{where}: the equity-components axis is a us-gaap axis")
    if member not in EQUITY_COMPONENT_MEMBERS:
        raise ValueError(f"{where}: not one of the admitted members {sorted(EQUITY_COMPONENT_MEMBERS)}")
    if not any(
        e["concept"] == source["concept"]
        and e.get("taxonomy", source_taxonomy) == source_taxonomy
        and e.get("equity_component") is None
        for e in earlier
    ):
        raise ValueError(
            f"{where}: must follow the undimensioned source of {source['concept']!r} in the "
            "same list, so the plain fact outranks the equity-component one"
        )


def _load_derivations(spec_version: str) -> tuple[DerivationRule, ...]:
    path = SPECS_DIR / f"{spec_version}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Derivation spec not found: {path}")
    data = yaml.safe_load(path.read_text())

    derivations: list[DerivationRule] = []
    for entry in data.get("derivations", []):
        operation = entry["operation"]
        if operation not in DERIVATION_OPERATIONS:
            raise ValueError(f"{path.name}: unknown derivation operation {operation!r}")
        kind = entry.get("kind")
        if kind not in DERIVATION_KINDS:
            raise ValueError(
                f"{path.name}: {entry['rule']!r} declares kind {kind!r}; must be one of "
                f"{sorted(DERIVATION_KINDS)} — a derivation has to say whether it is arithmetic "
                "or a judgment, because the methodology page presents them differently"
            )
        for field in ("note", "rationale"):
            if not entry.get(field):
                raise ValueError(
                    f"{path.name}: {entry['rule']!r} has no {field}. `note` explains the rule to "
                    "whoever maintains it; `rationale` is published verbatim on the public "
                    "methodology page. A derivation nobody can explain should not run."
                )
        operands = tuple(entry["operands"])
        if len(operands) != 2:
            raise ValueError(f"{path.name}: {operation!r} takes exactly 2 operands, got {len(operands)}")
        if entry["provenance_from"] not in operands:
            raise ValueError(
                f"{path.name}: provenance_from {entry['provenance_from']!r} is not one of "
                f"the operands {operands} — a derived fact must anchor to a fact it was built from"
            )
        requires_source = entry.get("requires_source") or {}
        unknown = set(requires_source) - set(operands)
        if unknown:
            raise ValueError(
                f"{path.name}: requires_source names {sorted(unknown)}, which are not operands "
                f"of {entry['rule']!r} — the constraint would never be checked"
            )
        derivations.append(
            DerivationRule(
                rule=entry["rule"],
                kind=kind,
                canonical_concept=entry["canonical_concept"],
                operation=operation,
                operands=operands,
                provenance_from=entry["provenance_from"],
                note=entry.get("note"),
                rationale=entry.get("rationale"),
                requires_source=tuple(
                    (operand, tuple(sources)) for operand, sources in sorted(requires_source.items())
                ),
            )
        )
    return tuple(derivations)


def _load_dimensioned_rules(spec_version: str) -> tuple[DimensionedRule, ...]:
    """Load `dimensioned_concepts` from a taxonomy spec, if it declares any."""
    data = yaml.safe_load((SPECS_DIR / f"{spec_version}.yaml").read_text())
    taxonomy = data["taxonomy"]
    rules: list[DimensionedRule] = []
    for canonical_concept, body in (data.get("dimensioned_concepts") or {}).items():
        axis = body.get("axis")
        if not axis:
            raise ValueError(
                f"{spec_version}: dimensioned concept {canonical_concept!r} declares no axis — "
                "without one it cannot be told apart from an undimensioned fact"
            )
        for priority, source in enumerate(body["sources"]):
            rules.append(
                DimensionedRule(
                    canonical_concept=canonical_concept,
                    # A filer's CUSTOM tag lives in its own namespace (Story 13.5a:
                    # cpb:SegmentOperatingEarnings is stored with taxonomy `cpb`), so a
                    # source may name its taxonomy; the file's is the default.
                    source_taxonomy=source.get("taxonomy", taxonomy),
                    source_concept=source["concept"],
                    axis=axis,
                    priority=priority,
                    note=source.get("note") or body.get("note"),
                    period_policy=body.get("period_policy", "fiscal_year_end"),
                    issuers=tuple(str(cik) for cik in (body.get("issuers") or ())),
                )
            )
            if rules[-1].period_policy not in DIMENSIONED_PERIOD_POLICIES:
                raise ValueError(
                    f"{spec_version}: dimensioned concept {canonical_concept!r} declares "
                    f"unknown period_policy {rules[-1].period_policy!r}; expected one of "
                    f"{sorted(DIMENSIONED_PERIOD_POLICIES)}"
                )
    return tuple(rules)


def _load_brand_members(spec_version: str) -> tuple[BrandMember, ...]:
    data = yaml.safe_load((SPECS_DIR / f"{spec_version}.yaml").read_text())
    members: list[BrandMember] = []
    for issuer_cik, entries in (data.get("brand_members") or {}).items():
        for member_key, body in entries.items():
            aliases = tuple(body["aliases"])
            if not aliases:
                raise ValueError(f"{spec_version}: member {member_key!r} declares no aliases")
            members.append(
                BrandMember(
                    issuer_cik=str(issuer_cik),
                    member_key=member_key,
                    label=body["label"],
                    aliases=aliases,
                    kind=body.get("kind", "named_brand"),
                    brand_axis=body.get("brand_axis"),
                    maps_to=body.get("maps_to"),
                    canonical_concepts=tuple(body.get("canonical_concepts") or ()),
                    note=body.get("note"),
                )
            )
    return tuple(members)


SEGMENT_KIND = "segment"
# Every key the segment loader READS. Anything else (maps_to, canonical_concepts,
# kind) would be accepted and silently dropped, so it is rejected instead.
_SEGMENT_BLOCK_KEYS = frozenset({"axis", "members"})
_SEGMENT_MEMBER_KEYS = frozenset({"label", "aliases", "note"})


def _load_segment_members(spec_version: str) -> tuple[BrandMember, ...]:
    """Load `segment_members` — a filer's reportable segments (Story 13.5a).

    Kept OUT of `brand_members` on purpose: 13.4a's brand resolver builds its
    lookup from BRAND_MEMBERS, so a segment declared there would come back as a
    "brand". These resolve canonicalization only, and only on their own axis.
    """
    data = yaml.safe_load((SPECS_DIR / f"{spec_version}.yaml").read_text())
    members: list[BrandMember] = []
    for issuer_cik, block in (data.get("segment_members") or {}).items():
        unread = sorted(set(block) - _SEGMENT_BLOCK_KEYS)
        if unread:
            raise ValueError(
                f"{spec_version}: segment_members for issuer {issuer_cik} declares "
                f"{unread}, which no code reads"
            )
        axis = block.get("axis")
        if not axis:
            raise ValueError(
                f"{spec_version}: segment_members for issuer {issuer_cik} declares no axis"
            )
        for member_key, body in (block.get("members") or {}).items():
            unread = sorted(set(body) - _SEGMENT_MEMBER_KEYS)
            if unread:
                # A segment's concepts are the rules on its axis; it cannot route.
                raise ValueError(
                    f"{spec_version}: segment {member_key!r} declares {unread}, which no "
                    "code reads"
                )
            raw_aliases = body.get("aliases")
            # The same trap 13.4a closed for segment brands: a scalar is iterable,
            # so `aliases: cpb:Foo` would load as one-character aliases.
            if raw_aliases is not None and not isinstance(raw_aliases, list):
                raise ValueError(
                    f"{spec_version}: segment {member_key!r} declares aliases as "
                    f"{type(raw_aliases).__name__}, not a list"
                )
            aliases = tuple(raw_aliases or ())
            if not aliases or not all(isinstance(a, str) and a for a in aliases):
                raise ValueError(
                    f"{spec_version}: segment {member_key!r} declares no usable aliases"
                )
            members.append(
                BrandMember(
                    issuer_cik=str(issuer_cik),
                    member_key=member_key,
                    label=body["label"],
                    aliases=aliases,
                    kind=SEGMENT_KIND,
                    note=body.get("note"),
                    axis=axis,
                )
            )
    return tuple(members)


def _check_segment_members(
    segments: tuple[BrandMember, ...],
    brands: tuple[BrandMember, ...],
    segment_brands: tuple[SegmentBrandMember, ...],
    dimensioned: tuple[DimensionedRule, ...],
) -> None:
    """A segment must be reachable, must never also be a brand, and must sit on
    an axis that ONLY segment rules read.

    Checked against the rules the pipeline executes: a segment on an axis no rule
    applicable to its filer reads would resolve nothing (an inert declaration).
    The last condition is what makes `_resolve_members`' two axis guards safe:
    declaring a segment axis hands every rule on it, for that filer, to segments.
    On a rule brands also use, a segment would resolve BRAND concepts and the
    filer's brands would stop resolving (13.5a review F2).
    """
    brand_keys = {(b.issuer_cik, b.member_key) for b in brands}
    segment_axes = {(s.issuer_cik, s.axis) for s in segments}
    brand_axes = {(b.issuer_cik, b.brand_axis) for b in brands if b.brand_axis} | {
        (s.issuer_cik, s.axis) for s in segment_brands
    }
    for segment in segments:
        if (segment.issuer_cik, segment.member_key) in brand_keys:
            raise ValueError(
                f"segment {segment.member_key!r} for issuer {segment.issuer_cik} is also "
                "declared a brand member — one key, two meanings"
            )
        reading = [
            rule
            for rule in dimensioned
            if rule.axis == segment.axis
            and (not rule.issuers or segment.issuer_cik in rule.issuers)
        ]
        if not reading:
            raise ValueError(
                f"segment {segment.member_key!r} for issuer {segment.issuer_cik} is on "
                f"{segment.axis}, which no dimensioned rule reads for that filer — it "
                "could never resolve a fact"
            )
        # A segment rule is one scoped to filers that ALL declare segments on its
        # axis; an unscoped rule, or one shared with a brand filer, is a brand rule.
        shared = sorted(
            rule.canonical_concept
            for rule in reading
            if not rule.issuers
            or any((cik, rule.axis) not in segment_axes for cik in rule.issuers)
        )
        if shared or (segment.issuer_cik, segment.axis) in brand_axes:
            raise ValueError(
                f"segment {segment.member_key!r} for issuer {segment.issuer_cik} is on "
                f"{segment.axis}, which must be read only by segment rules; it is also "
                f"read by {shared or 'a brand identity declaration'}"
            )


def _load_segment_brand_members(spec_version: str) -> tuple[SegmentBrandMember, ...]:
    """Load `segment_brand_members` — brands carried on a second axis (Story 13.4a)."""
    data = yaml.safe_load((SPECS_DIR / f"{spec_version}.yaml").read_text())
    members: list[SegmentBrandMember] = []
    for issuer_cik, block in (data.get("segment_brand_members") or {}).items():
        axis = block.get("axis")
        if not axis:
            raise ValueError(
                f"{spec_version}: segment_brand_members for issuer {issuer_cik} declares no "
                "axis — without one there is no way to tell which dimension carries the brand"
            )
        for brand_key, body in (block.get("members") or {}).items():
            raw_aliases = body.get("aliases")
            # A scalar `aliases: qsr:Foo` used to become ('q','s','r',...) — seven
            # single-character aliases that match nothing, i.e. a declaration that
            # loads clean and is inert.
            if raw_aliases is not None and not isinstance(raw_aliases, list):
                raise ValueError(
                    f"{spec_version}: segment brand {brand_key!r} declares aliases as "
                    f"{type(raw_aliases).__name__}, not a list — a scalar would be read "
                    "character by character and match nothing"
                )
            aliases = tuple(raw_aliases or ())
            if not aliases:
                raise ValueError(
                    f"{spec_version}: segment brand {brand_key!r} declares no aliases"
                )
            if not isinstance(body.get("label"), str) or not body["label"].strip():
                raise ValueError(
                    f"{spec_version}: segment brand {brand_key!r} declares no usable label — "
                    "a blank label renders as an unnamed brand"
                )
            if "kind" not in body:
                raise ValueError(
                    f"{spec_version}: segment brand {brand_key!r} declares no kind — "
                    "defaulting it to named_brand would assert something nobody checked"
                )
            members.append(
                SegmentBrandMember(
                    issuer_cik=str(issuer_cik),
                    axis=axis,
                    brand_key=brand_key,
                    label=body["label"],
                    aliases=aliases,
                    kind=body.get("kind", "named_brand"),
                    note=body.get("note"),
                )
            )
    return tuple(members)


def _load_excluded_members(spec_version: str) -> tuple[ExcludedMember, ...]:
    data = yaml.safe_load((SPECS_DIR / f"{spec_version}.yaml").read_text())
    return _parse_excluded_members(spec_version, data)


def _parse_excluded_members(spec_version: str, data: dict) -> tuple[ExcludedMember, ...]:
    excluded: list[ExcludedMember] = []
    for issuer_cik, entries in (data.get("excluded_members") or {}).items():
        for member_key, body in entries.items():
            if not body.get("axis"):
                raise ValueError(
                    f"{spec_version}: excluded member {member_key!r} declares no axis — an "
                    "exclusion speaks only for the axis it was verified on"
                )
            raw_concepts = body.get("source_concepts")
            if raw_concepts is not None and not isinstance(raw_concepts, list):
                raise ValueError(
                    f"{spec_version}: excluded member {member_key!r} declares source_concepts "
                    f"as {type(raw_concepts).__name__}, not a list — a scalar would be read "
                    "character by character and match nothing"
                )
            excluded.append(
                ExcludedMember(
                    issuer_cik=str(issuer_cik),
                    member_key=member_key,
                    aliases=tuple(body["aliases"]),
                    reason=body.get("reason") or "",
                    axis=body["axis"],
                    source_concepts=tuple(raw_concepts or ()),
                )
            )
    return tuple(excluded)


def _check_exclusions(
    members: tuple[BrandMember, ...],
    excluded: tuple[ExcludedMember, ...],
    dimensioned: tuple[DimensionedRule, ...],
) -> None:
    """An exclusion must say why, must not contradict a mapping, and must be able
    to fire.

    A member both mapped and excluded would be silently resolved (the lookup
    wins) while the spec claims it is kept out, which is the conformance rule's
    failure shape: the claim false and nothing failing.

    Reachability (Story 13.4b) is checked against the rules the pipeline actually
    runs, never against another declaration: canonicalization only ever looks at
    a fact on an axis some applicable rule reads, so an exclusion on any other
    axis suppresses nothing. us-gaap_v17 shipped seven such exclusions out of
    nine. `dimensioned` is required rather than defaulted, so no caller can skip
    the check by omission.
    """
    mapped = {(m.issuer_cik, alias): m.member_key for m in members for alias in m.aliases}
    for entry in excluded:
        if not entry.reason.strip():
            raise ValueError(
                f"excluded member {entry.member_key!r} states no reason — an exclusion "
                "is a mapping decision and has to carry its argument"
            )
        if not entry.aliases:
            raise ValueError(f"excluded member {entry.member_key!r} declares no aliases")
        for alias in entry.aliases:
            owner = mapped.get((entry.issuer_cik, alias))
            if owner is not None:
                raise ValueError(
                    f"{alias!r} is both mapped (as {owner!r}) and excluded (as "
                    f"{entry.member_key!r}) for issuer {entry.issuer_cik}"
                )

    # The lookup has one decision per identity. Validate that before publishing
    # a spec, so a later declaration cannot silently discard a verified scope.
    build_exclusion_index(excluded)

    for entry in excluded:
        read_on_axis = {
            rule.source_concept
            for rule in dimensioned
            if rule.axis == entry.axis
            and (not rule.issuers or entry.issuer_cik in rule.issuers)
        }
        if not read_on_axis:
            raise ValueError(
                f"excluded member {entry.member_key!r} is unreachable: no dimensioned rule "
                f"reads {entry.axis} for issuer {entry.issuer_cik}, so it could never suppress "
                "anything — an inert exclusion reads exactly like an enforced one"
            )
        unread = sorted(set(entry.source_concepts) - read_on_axis)
        if unread:
            raise ValueError(
                f"excluded member {entry.member_key!r} is unreachable for {unread}: no "
                f"dimensioned rule reads those concepts on {entry.axis} for issuer "
                f"{entry.issuer_cik}"
            )


def build_exclusion_index(
    excluded: tuple[ExcludedMember, ...],
) -> dict[tuple[str, str, str], ExcludedMember]:
    """One unambiguous decision per (issuer_cik, axis, member AS FILED)."""
    index: dict[tuple[str, str, str], ExcludedMember] = {}
    for entry in excluded:
        for alias in entry.aliases:
            key = (entry.issuer_cik, entry.axis, alias)
            owner = index.get(key)
            if owner is not None:
                raise ValueError(
                    f"exclusion alias {alias!r} is claimed by both {owner.member_key!r} "
                    f"and {entry.member_key!r} on {entry.axis} for issuer {entry.issuer_cik} "
                    "— combine the verified source concepts in one declaration"
                )
            index[key] = entry
    return index


MEMBER_KINDS = frozenset(
    {"named_brand", "aggregate", "residual", "disclosure", "segment_scoped"}
)


def _check_brand_identity(
    members: tuple[BrandMember, ...],
    segment_members: tuple[SegmentBrandMember, ...],
    excluded: tuple[ExcludedMember, ...] = (),
    dimensioned: tuple[DimensionedRule, ...] = (),
) -> None:
    """Every identity declaration must be reachable and unambiguous (Story 13.4a).

    An inert declaration reads exactly like an enforced one, which is this
    project's recurring failure shape — `excluded_members` was itself added to
    satisfy the conformance rule and then shipped three exclusions no rule could
    reach. So each check below rejects at LOAD rather than resolving to nothing at
    read time.
    """
    for member in members:
        if member.kind not in MEMBER_KINDS:
            raise ValueError(
                f"member {member.member_key!r} declares unknown kind {member.kind!r}; "
                f"expected one of {sorted(MEMBER_KINDS)}"
            )
        # A segment_scoped member promises the brand is somewhere else. If that
        # somewhere does not exist, every row through this member resolves to no
        # brand at all, silently.
        if member.kind == "segment_scoped":
            if not member.brand_axis:
                raise ValueError(
                    f"member {member.member_key!r} is segment_scoped but names no brand_axis — "
                    "it claims the brand is on another axis without saying which"
                )
            reachable = any(
                s.issuer_cik == member.issuer_cik and s.axis == member.brand_axis
                for s in segment_members
            )
            if not reachable:
                raise ValueError(
                    f"member {member.member_key!r} points at brand_axis "
                    f"{member.brand_axis!r} for issuer {member.issuer_cik}, which declares no "
                    "segment_brand_members on that axis — every row through it would resolve "
                    "to no brand"
                )
        elif member.brand_axis:
            raise ValueError(
                f"member {member.member_key!r} names a brand_axis but its kind is "
                f"{member.kind!r} — only a segment_scoped member defers its identity"
            )

    # An alias claimed twice within one filer makes the winner load-order-dependent,
    # which is the same defect the source_to_canonical check above guards against.
    # Aliases of ORDINARY members and of EXCLUSIONS share this namespace: the
    # resolver reads `member_key` and the segment axis out of ONE context, so one
    # string meaning two things for one filer is ambiguous wherever it is declared.
    member_aliases = {
        (m.issuer_cik, alias): m.member_key for m in members for alias in m.aliases
    }
    excluded_aliases = {
        (e.issuer_cik, alias): e.member_key for e in excluded for alias in e.aliases
    }
    claimed: dict[tuple[str, str, str], str] = {}
    seen_keys: dict[tuple[str, str], str] = {}
    for segment in segment_members:
        if segment.kind not in MEMBER_KINDS:
            raise ValueError(
                f"segment brand {segment.brand_key!r} declares unknown kind "
                f"{segment.kind!r}; expected one of {sorted(MEMBER_KINDS)}"
            )
        # A stable key IS an identity. Two declarations sharing one key, with
        # different labels, make the label that reaches a reader depend on which
        # alias the row happened to carry.
        key_owner = seen_keys.get((segment.issuer_cik, segment.brand_key))
        if key_owner is not None and key_owner != segment.label:
            raise ValueError(
                f"segment brand_key {segment.brand_key!r} is declared twice for issuer "
                f"{segment.issuer_cik} with different labels ({key_owner!r} and "
                f"{segment.label!r}) — a stable key must name one brand"
            )
        seen_keys[(segment.issuer_cik, segment.brand_key)] = segment.label

        for alias in segment.aliases:
            owner = member_aliases.get((segment.issuer_cik, alias))
            if owner is not None:
                raise ValueError(
                    f"{alias!r} is declared both as brand member {owner!r} and as segment "
                    f"brand {segment.brand_key!r} for issuer {segment.issuer_cik}"
                )
            suppressed = excluded_aliases.get((segment.issuer_cik, alias))
            if suppressed is not None:
                raise ValueError(
                    f"{alias!r} is declared both as excluded member {suppressed!r} and as "
                    f"segment brand {segment.brand_key!r} for issuer {segment.issuer_cik}"
                )
            scoped = (segment.issuer_cik, segment.axis, alias)
            claimer = claimed.get(scoped)
            if claimer is not None and claimer != segment.brand_key:
                raise ValueError(
                    f"{alias!r} is claimed by both {claimer!r} and {segment.brand_key!r} "
                    f"on {segment.axis} for issuer {segment.issuer_cik}"
                )
            claimed[scoped] = segment.brand_key

    # A segment axis nobody defers to is decoration: it resolves nothing, and
    # reads like a working declaration.
    deferred = {
        (m.issuer_cik, m.brand_axis) for m in members if m.kind == "segment_scoped"
    }
    for segment in segment_members:
        if (segment.issuer_cik, segment.axis) not in deferred:
            raise ValueError(
                f"segment_brand_members declares {segment.axis} for issuer "
                f"{segment.issuer_cik}, but no member of that filer is segment_scoped onto "
                "it — nothing would ever read these declarations"
            )

    # THE REACHABILITY CHECK THAT ACTUALLY BITES. Everything above compares
    # declarations against each other, so one typo repeated in BOTH `brand_axis`
    # and `segment_brand_members.axis` satisfied all of it while every row
    # resolved to insufficient_data — a declaration that reads enforced and is
    # inert, inside the mechanism added to prevent exactly that. The brand axis
    # has to be a SECOND dimension of the same fact, never the mapped axis the
    # member itself is read from.
    if dimensioned:
        rule_axes: dict[str, set[str]] = {}
        every_filer_axes = {r.axis for r in dimensioned if not r.issuers}
        for rule in dimensioned:
            for cik in rule.issuers:
                rule_axes.setdefault(cik, set()).add(rule.axis)
        for member in members:
            if member.kind != "segment_scoped":
                continue
            reachable = rule_axes.get(member.issuer_cik, set()) | every_filer_axes
            if member.brand_axis in reachable:
                raise ValueError(
                    f"member {member.member_key!r} defers identity to "
                    f"{member.brand_axis!r}, which is a MAPPED axis for issuer "
                    f"{member.issuer_cik} — the brand axis must be a second dimension of "
                    "the same fact, not the axis the member itself is read from"
                )
            if not reachable:
                raise ValueError(
                    f"issuer {member.issuer_cik} declares a segment_scoped member but no "
                    "dimensioned rule reads any axis for it — nothing would ever produce a "
                    "row for this declaration to resolve"
                )


def _resolve_members(
    dimensioned: tuple[DimensionedRule, ...], members: tuple[BrandMember, ...]
) -> dict[tuple[str, str, str, str, str], tuple[str, str]]:
    """Build the (issuer, taxonomy, concept, axis, member-as-filed) lookup.

    A member with no `maps_to` resolves EVERY dimensioned concept declared on
    its axis — a brand has a carrying value, an impairment and an acquisition
    value, all read through the same member. A member with `maps_to` resolves
    only that concept, so CPB's within-10%-coverage member does not also claim
    to be a brand's carrying value.
    """
    declared = {rule.canonical_concept for rule in dimensioned}
    # A concept some member redirects to is reachable ONLY through that redirect.
    # Inferred rather than declared twice, so adding a redirected member cannot
    # forget to exempt its concept. Without this every brand member also claims
    # CPB's within-10%-coverage aggregate, which shares its source concept with
    # per-brand carrying value — caught by the one-meaning check below the first
    # time this function ran against the real spec.
    redirect_targets = {member.maps_to for member in members if member.maps_to}
    # (issuer, axis) pairs that carry declared SEGMENTS. A brand member never
    # resolves a rule on one of these, so "Raos" can never become a segment
    # revenue even if a filer ever tagged it there (Story 13.5a).
    segment_axes = {(m.issuer_cik, m.axis) for m in members if m.axis}
    resolution: dict[tuple[str, str, str, str, str], tuple[str, str]] = {}
    claimed: dict[tuple[str, str], str] = {}
    for member in members:
        if member.maps_to and member.maps_to not in declared:
            raise ValueError(
                f"member {member.member_key!r} maps_to {member.maps_to!r}, which no "
                f"dimensioned concept declares — the redirect would never fire"
            )
        unknown_concepts = set(member.canonical_concepts) - declared
        if unknown_concepts:
            raise ValueError(
                f"member {member.member_key!r} names unknown canonical concepts "
                f"{sorted(unknown_concepts)}"
            )
        if member.maps_to and member.canonical_concepts:
            raise ValueError(
                f"member {member.member_key!r} cannot use both maps_to and "
                "canonical_concepts — the member would have two competing routing shapes"
            )
        for alias in member.aliases:
            owner = claimed.get((member.issuer_cik, alias))
            if owner is not None and owner != member.member_key:
                raise ValueError(
                    f"{alias!r} is claimed by both {owner!r} and {member.member_key!r} for "
                    f"issuer {member.issuer_cik} — one member name is one brand"
                )
            claimed[(member.issuer_cik, alias)] = member.member_key
            for rule in dimensioned:
                if rule.issuers and member.issuer_cik not in rule.issuers:
                    continue  # not member-tagged by this filer; see DimensionedRule.issuers
                if member.axis and rule.axis != member.axis:
                    continue  # a segment resolves only its own axis (Story 13.5a)
                if not member.axis and (member.issuer_cik, rule.axis) in segment_axes:
                    continue  # ...and a brand never resolves on a segment axis
                if member.maps_to:
                    if rule.canonical_concept != member.maps_to:
                        continue
                elif member.canonical_concepts:
                    if rule.canonical_concept not in member.canonical_concepts:
                        continue
                elif rule.canonical_concept in redirect_targets:
                    continue
                key = (
                    member.issuer_cik,
                    rule.source_taxonomy,
                    rule.source_concept,
                    rule.axis,
                    alias,
                )
                existing = resolution.get(key)
                if existing is not None and existing != (rule.canonical_concept, member.member_key):
                    raise ValueError(
                        f"{key} resolves to both {existing} and "
                        f"{(rule.canonical_concept, member.member_key)} — a dimensioned fact "
                        "must have exactly one canonical meaning"
                    )
                resolution[key] = (rule.canonical_concept, member.member_key)
    return resolution


def _resolve_member_metadata(
    dimensioned: tuple[DimensionedRule, ...],
    resolution: dict[tuple[str, str, str, str, str], tuple[str, str]],
) -> tuple[
    dict[tuple[str, str, str, str, str], int],
    dict[tuple[str, str, str, str, str], str],
]:
    """Attach source priority and period policy to each resolved raw key."""
    priorities: dict[tuple[str, str, str, str, str], int] = {}
    policies: dict[tuple[str, str, str, str, str], str] = {}
    for key, (canonical_concept, _member_key) in resolution.items():
        issuer_cik, taxonomy, source_concept, axis, _member = key
        matching = [
            rule
            for rule in dimensioned
            if rule.canonical_concept == canonical_concept
            and rule.source_taxonomy == taxonomy
            and rule.source_concept == source_concept
            and rule.axis == axis
            and (not rule.issuers or issuer_cik in rule.issuers)
        ]
        if not matching:  # pragma: no cover - _resolve_members emits valid keys only
            raise ValueError(f"no dimensioned rule metadata exists for resolved member key {key}")
        policy_set = {rule.period_policy for rule in matching}
        if len(policy_set) != 1:
            raise ValueError(
                f"{key} has conflicting period policies {sorted(policy_set)} — "
                "one raw fact cannot have two period-selection rules"
            )
        priorities[key] = min(rule.priority for rule in matching)
        policies[key] = matching[0].period_policy
    return priorities, policies


@lru_cache(maxsize=None)
def load_mapping_spec() -> MappingSpec:
    """Load and cache the mapping set named by specs/registry.yaml."""
    registry = yaml.safe_load((SPECS_DIR / "registry.yaml").read_text())

    rules: tuple[MappingRule, ...] = ()
    dimensioned: tuple[DimensionedRule, ...] = ()
    members: tuple[BrandMember, ...] = ()
    segment_members: tuple[SegmentBrandMember, ...] = ()
    segments: tuple[BrandMember, ...] = ()
    excluded: tuple[ExcludedMember, ...] = ()
    for spec_version in registry["taxonomies"].values():
        rules += _load_taxonomy_rules(spec_version)
        dimensioned += _load_dimensioned_rules(spec_version)
        members += _load_brand_members(spec_version)
        segment_members += _load_segment_brand_members(spec_version)
        segments += _load_segment_members(spec_version)
        excluded += _load_excluded_members(spec_version)
    _check_segment_members(segments, members, segment_members, dimensioned)
    # Exclusions and resolution see brands AND segments (an alias excluded and
    # mapped as a segment is the same contradiction); brand identity sees brands only.
    _check_exclusions(members + segments, excluded, dimensioned)
    _check_brand_identity(members, segment_members, excluded, dimensioned)

    # Equity-component sources share their tag's (taxonomy, concept) key with the
    # undimensioned source, so they are indexed apart; folding them into the
    # dicts below would overwrite the plain tag's priority with theirs.
    plain = tuple(r for r in rules if r.equity_component is None)
    equity_component_sources: dict[tuple[str, str, str], tuple[str, int]] = {}
    for rule in rules:
        if rule.equity_component is None:
            continue
        key = (rule.source_taxonomy, rule.source_concept, rule.equity_component)
        if key in equity_component_sources:
            raise ValueError(f"{key} is declared twice as an equity-component source")
        equity_component_sources[key] = (rule.canonical_concept, rule.priority)

    # One source tag must not map to two canonical concepts: canonicalization looks
    # up (taxonomy, concept) and a duplicate would make the winner load-order-dependent.
    seen: dict[tuple[str, str], str] = {}
    for rule in plain:
        key = (rule.source_taxonomy, rule.source_concept)
        if key in seen and seen[key] != rule.canonical_concept:
            raise ValueError(
                f"{key} maps to both {seen[key]!r} and {rule.canonical_concept!r} — "
                "one source concept may map to only one canonical concept"
            )
        seen[key] = rule.canonical_concept
        if not rule.like_for_like and not rule.mismatch_reason:
            raise ValueError(
                f"{key} is marked like_for_like: false without a mismatch_reason — "
                "the caveat shown to a user has to say what differs"
            )

    member_resolution = _resolve_members(dimensioned, members + segments)
    member_source_priority, member_period_policy = _resolve_member_metadata(
        dimensioned, member_resolution
    )

    return MappingSpec(
        mapping_version=registry["mapping_version"],
        rules=rules,
        derivations=_load_derivations(registry["derivations"]),
        source_to_canonical=dict(seen),
        source_priority={(r.source_taxonomy, r.source_concept): r.priority for r in plain},
        source_mismatch={
            (r.source_taxonomy, r.source_concept): r.mismatch_reason
            for r in plain
            if not r.like_for_like and r.mismatch_reason
        },
        source_excluded_issuers={
            (r.source_taxonomy, r.source_concept): frozenset(r.excludes_issuers)
            for r in plain
            if r.excludes_issuers
        },
        source_excluded_accessions={
            (r.source_taxonomy, r.source_concept): frozenset(r.excludes_accessions)
            for r in plain
            if r.excludes_accessions
        },
        source_constraints={
            (r.source_taxonomy, r.source_concept): SourceConstraint(
                exact_fiscal_year_end=r.exact_fiscal_year_end,
                only_forms=frozenset(r.only_forms),
                originally_filed_only=r.originally_filed_only,
            )
            for r in plain
            if r.exact_fiscal_year_end or r.only_forms or r.originally_filed_only
        },
        equity_component_sources=equity_component_sources,
        # A concept-level fact, not a per-taxonomy one — the union across whichever
        # taxonomy spec(s) declared it, so a concept flagged in only one taxonomy
        # (capex, us-gaap only as of v10) still normalizes consistently everywhere
        # it appears.
        non_negative_concepts=frozenset(r.canonical_concept for r in rules if r.non_negative),
        dimensioned_rules=dimensioned,
        brand_members=members,
        segment_brand_members=segment_members,
        segment_members=segments,
        excluded_members=excluded,
        member_resolution=member_resolution,
        member_source_priority=member_source_priority,
        member_period_policy=member_period_policy,
    )


_SPEC = load_mapping_spec()

MAPPING_VERSION: str = _SPEC.mapping_version
MAPPING_RULES: tuple[MappingRule, ...] = _SPEC.rules
DERIVATION_RULES: tuple[DerivationRule, ...] = _SPEC.derivations

# Source (taxonomy, concept) -> canonical concept, for quick lookup during canonicalization.
SOURCE_TO_CANONICAL: dict[tuple[str, str], str] = _SPEC.source_to_canonical

# Source (taxonomy, concept) -> priority, consulted by canonicalize.py's rank() so that
# when several source concepts map to the same canonical concept (e.g. the shares_outstanding
# fallback chain) the lower-priority-number concept wins outright rather than being compared
# for value-ambiguity against a fundamentally different measurement.
SOURCE_PRIORITY: dict[tuple[str, str], int] = _SPEC.source_priority

# Source (taxonomy, concept) -> why a value from it is not strictly comparable across
# filers. Consulted by scoring to annotate a run, never to alter or suppress a number.
SOURCE_MISMATCH: dict[tuple[str, str], str] = _SPEC.source_mismatch

# Source (taxonomy, concept) -> CIKs for which canonicalize_issuer must never admit a
# fact from this source as a candidate — a proven-safe fallback for the filers it was
# added for can still be wrong for a specific other issuer (AD-16: never silently
# resolve a value known to be wrong for that issuer).
SOURCE_EXCLUDED_ISSUERS: dict[tuple[str, str], frozenset[str]] = _SPEC.source_excluded_issuers

# Source (taxonomy, concept) -> accession numbers whose facts must never be admitted
# as candidates for this source — one SPECIFIC FILING's own tagged data for this
# concept is wrong (confirmed by comparing it against the same issuer's later,
# corrected comparatives), not the tag itself. An accession number already implies
# its issuer, so no per-issuer keying is needed the way SOURCE_EXCLUDED_ISSUERS has.
SOURCE_EXCLUDED_ACCESSIONS: dict[tuple[str, str], frozenset[str]] = _SPEC.source_excluded_accessions

# Canonical concepts (e.g. "capex") that are definitionally non-negative magnitudes.
# canonicalize.py takes abs(value) for these at selection time, before the
# ambiguity check, so a filer's own sign-convention error doesn't get selected
# outright (a lone wrong-signed candidate) or flagged as an unresolvable conflict
# (two candidates agreeing on magnitude but disagreeing on sign).
NON_NEGATIVE_CONCEPTS: frozenset[str] = _SPEC.non_negative_concepts

# Source (taxonomy, concept) -> exact-fiscal-year-end and form-type limits (Ops 38).
SOURCE_CONSTRAINTS: dict[tuple[str, str], SourceConstraint] = _SPEC.source_constraints

# (taxonomy, concept, StatementEquityComponentsAxis member) -> (canonical concept,
# priority). AD-3 rule 0's one exception, Ops 38: see EQUITY_COMPONENTS_AXIS.
EQUITY_COMPONENT_SOURCES: dict[tuple[str, str, str], tuple[str, int]] = _SPEC.equity_component_sources

# Dimensioned mapping (Story 13.3). These resolve facts that carry an explicit
# XBRL member; AD-3 rule 0 keeps such facts out of the undimensioned lookups
# above, and canonicalize.py routes them here instead.
DIMENSIONED_RULES: tuple[DimensionedRule, ...] = _SPEC.dimensioned_rules
BRAND_MEMBERS: tuple[BrandMember, ...] = _SPEC.brand_members
# A filer's reportable segments (Story 13.5a). Canonicalization resolves them;
# 13.4a's brand resolver never sees them.
SEGMENT_MEMBERS: tuple[BrandMember, ...] = _SPEC.segment_members
# (issuer, axis) pairs that name a SEGMENT, never a brand. A brand row carrying
# one of these axes is qualified by it, so it is never brand identity.
SEGMENT_AXES: frozenset[tuple[str, str]] = frozenset(
    (m.issuer_cik, m.axis) for m in SEGMENT_MEMBERS if m.axis
)
# Known members deliberately kept out of every dimensioned concept. Consulted by
# canonicalize.py only to stay silent about them; they never resolve anything.
EXCLUDED_MEMBERS: tuple[ExcludedMember, ...] = _SPEC.excluded_members
EXCLUSION_INDEX: dict[tuple[str, str, str], ExcludedMember] = build_exclusion_index(
    EXCLUDED_MEMBERS
)


def is_excluded(
    issuer_cik: str,
    source_concept: str,
    axis: str,
    member: str,
    *,
    index: dict[tuple[str, str, str], ExcludedMember] = EXCLUSION_INDEX,
) -> bool:
    """Whether a recorded decision rules on this unresolved dimensioned fact.

    Matches the issuer, the axis and the member as filed — and the source
    concept, when the exclusion declares the concepts it was observed on. The
    same member anywhere else is a fact nobody has ruled on, and is flagged.
    """
    entry = index.get((issuer_cik, axis, member))
    if entry is None:
        return False
    return not entry.source_concepts or source_concept in entry.source_concepts

# (issuer_cik, taxonomy, source concept, axis, member as filed) -> (canonical
# concept, stable member_key). The member goes IN as the filer wrote it that
# year and the stable key comes OUT, which is what makes CPB's renames
# invisible to everything downstream.
MEMBER_RESOLUTION: dict[tuple[str, str, str, str, str], tuple[str, str]] = _SPEC.member_resolution

# Same raw-member key as MEMBER_RESOLUTION -> source priority / period policy.
# Separate maps keep the existing public lookup tuple stable for callers that do
# not participate in selection.
MEMBER_SOURCE_PRIORITY: dict[tuple[str, str, str, str, str], int] = _SPEC.member_source_priority
MEMBER_PERIOD_POLICIES: dict[tuple[str, str, str, str, str], str] = _SPEC.member_period_policy

# Brands carried on a second axis of the same fact (Story 13.4a). Read-time
# identity; canonicalize.py neither reads nor writes these.
SEGMENT_BRAND_MEMBERS: tuple[SegmentBrandMember, ...] = _SPEC.segment_brand_members

# (issuer_cik, member_key) -> human label, for presentation only. Never used for
# selection: labels are the spec's words, keys are the identity.
#
# Keyed by ISSUER as well as member, because a member key is only unique within
# its filer — `us-gaap:TradeNamesMember` is already used by QSR and the spec's own
# comment warns it "can be used by two filers for different assets". Keyed on
# member_key alone (as this was until 13.4a), the second filer to use a generic
# key would silently overwrite the first one's label, and the collision would
# surface as a wrong brand name on a page rather than as an error.
#
# A `segment_scoped` member is EXCLUDED and its segment brands are included, so
# every label in here is a brand identity. The first version held every
# brand_members entry and no segment brand, which meant
# MEMBER_LABELS[(QSR, "trade_names")] returned the generic "Trade names" for a
# stored row while MEMBER_LABELS[(QSR, "burger_king")] raised KeyError — the
# exact "label four brands the same" failure the resolver exists to prevent,
# reachable through the exported table instead. Found by the Codex round on
# `ff1e1d1`.
MEMBER_LABELS: dict[tuple[str, str], str] = {
    **{
        (m.issuer_cik, m.member_key): m.label
        for m in _SPEC.brand_members
        if m.kind != "segment_scoped"
    },
    **{(s.issuer_cik, s.brand_key): s.label for s in _SPEC.segment_brand_members},
}


async def seed_concept_mappings(session: AsyncSession, *, version: str = MAPPING_VERSION) -> int:
    """Insert the mapping rules for `version` if not already present. Returns rows added.

    Both kinds of rule are projected. A dimensioned rule carries its axis, which
    is what lets the projection show one source concept resolving two canonical
    concepts under two members; an undimensioned rule leaves axis NULL. The
    dedup key includes the axis for the same reason — without it the first rule
    for a source concept would suppress its dimensioned sibling, and the
    projection would silently under-report the rules canonicalization ran.
    """
    existing = set(
        (
            await session.execute(
                select(
                    ConceptMapping.canonical_concept,
                    ConceptMapping.source_taxonomy,
                    ConceptMapping.source_concept,
                    ConceptMapping.axis,
                ).where(ConceptMapping.mapping_version == version)
            )
        ).all()
    )
    added = 0
    projected: list[tuple[str, str, str, int, str | None]] = [
        (
            r.canonical_concept,
            r.source_taxonomy,
            r.source_concept,
            r.priority,
            # An equity-component source (Ops 38) shares its tag with the plain
            # source of the same concept; the axis is what tells the rows apart.
            EQUITY_COMPONENTS_AXIS if r.equity_component is not None else None,
        )
        for r in MAPPING_RULES
    ] + [
        (r.canonical_concept, r.source_taxonomy, r.source_concept, r.priority, r.axis)
        for r in DIMENSIONED_RULES
    ]
    for canonical_concept, source_taxonomy, source_concept, priority, axis in projected:
        if (canonical_concept, source_taxonomy, source_concept, axis) in existing:
            continue
        session.add(
            ConceptMapping(
                mapping_version=version,
                canonical_concept=canonical_concept,
                source_taxonomy=source_taxonomy,
                source_concept=source_concept,
                axis=axis,
                priority=priority,
            )
        )
        added += 1
    await session.flush()
    return added
